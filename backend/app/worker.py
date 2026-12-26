"""Background job worker: polls the SQLite queue and dispatches INGEST / ANALYZE / RENDER_CLIP."""
import asyncio
import json
import logging
import time
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.models import Clip, JobStatus, Project
from app.db.session import async_session_factory
from app.services.ingestion import ingest_source_async, sanitize_youtube_url, is_youtube_url
from app.services.jobs import job_manager
from app.services.rendering import render_clip
from app.services.storage import save_manifest

setup_logging()
logger = logging.getLogger("clippers.worker")

settings = get_settings()
_limit = max(1,min(2,settings.MAX_CONCURRENT_RENDERS))
_render_semaphore = asyncio.Semaphore(_limit)
_transcription_semaphore = asyncio.Semaphore(1)  # Only 1 transcription at a time to avoid VRAM contention
_worker_task: asyncio.Task | None = None
_stop = asyncio.Event()

# Jobs that failed with a transient error can be retried up to this many times.
MAX_JOB_RETRIES = 3


async def start_worker() -> None:
    global _worker_task
    from sqlalchemy import update
    from app.db.models import Job
    async with async_session_factory() as session:
        # Do not automatically restart old network downloads.
        await session.execute(update(Job).where(Job.status == JobStatus.DOWNLOADING).values(
            status=JobStatus.FAILED, error="Input interrupted. Retry to resume source ingestion."))
        await session.execute(update(Job).where(Job.status.not_in([
            JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED, JobStatus.QUEUED
        ])).values(status=JobStatus.QUEUED, progress=0, message="Recovered after restart"))
        await session.commit()
    _stop.clear()
    _worker_task = asyncio.create_task(_loop())
    logger.info("worker.started")


async def stop_worker() -> None:
    _stop.set()
    if _worker_task:
        await _worker_task


async def _loop() -> None:
    running = {}

    async def execute(job):
        try:
            current = await job_manager.get(job.id)
            if current and current.status == JobStatus.QUEUED:
                await _dispatch(current)
        except Exception:
            logger.exception("Unexpected worker failure for %s",job.id)
        finally:
            job_manager.active.discard(job.id)
            job_manager.cancelled.discard(job.id)
            running.pop(job.id,None)

    try:
        while not _stop.is_set():
            busy = {key for key,_ in running.values()}
            if len(running)<_limit+1:
                jobs = await _pop_queued(tuple(running))
                for job in jobs:
                    render = job.type=="RENDER_CLIP"
                    key = (job.result or {}).get("clip_id",job.id) if render else "pipeline"
                    if key in busy or (render and len(busy-{"pipeline"})>=_limit):
                        continue
                    job_manager.active.add(job.id)
                    running[job.id] = (key,asyncio.create_task(execute(job)))
                    busy.add(key)
            if running:
                await asyncio.wait([task for _,task in running.values()],timeout=.5,
                                   return_when=asyncio.FIRST_COMPLETED)
            else:
                await asyncio.sleep(.6)
    finally:
        await asyncio.gather(*(task for _,task in running.values()))


async def _pop_queued(active):
    async with async_session_factory() as session:
        from sqlalchemy import select
        from app.db.models import Job
        res = await session.execute(
            select(Job).where(Job.status == JobStatus.QUEUED,Job.id.not_in(active)).order_by(Job.created_at.asc())
        )
        return res.scalars().all()


async def _dispatch(job) -> None:
    job_id = job.id
    try:
        if job.type == "INGEST":
            await _handle_ingest(job, job_id)
        elif job.type == "ANALYZE":
            # Use transcription semaphore for ANALYZE jobs (they include Whisper transcription)
            async with _transcription_semaphore:
                from app.api.analysis import run_analysis_pipeline
                await run_analysis_pipeline(job_id, job.project_id, recut_style=(job.result or {}).get("recut"), edits=job.result)
        elif job.type == "RENDER_CLIP":
            async with _render_semaphore:
                await _handle_render_clip(job, job_id)
        else:
            await job_manager.update_progress(job_id, status=JobStatus.FAILED, error=f"Unknown job type {job.type}")
    except Exception as exc:  # noqa
        logger.exception("job.failed", extra={"job_id": job_id})
        # Retry transient failures up to MAX_JOB_RETRIES; re-queue as QUEUED.
        retries = int((job.result or {}).get("_retries", 0)) if job.result else 0
        if retries < MAX_JOB_RETRIES and job.status not in (JobStatus.COMPLETED, JobStatus.CANCELLED):
            new_result = dict(job.result or {})
            new_result["_retries"] = retries + 1
            new_result["_last_error"] = str(exc)[:500]
            await job_manager.update_progress(
                job_id,
                status=JobStatus.QUEUED,
                progress=0,
                message=f"Retrying ({retries + 1}/{MAX_JOB_RETRIES}) after error: {str(exc)[:120]}",
                result=new_result,
            )
            logger.info("job.retry", extra={"job_id": job_id, "retry": retries + 1})
        else:
            await job_manager.update_progress(job_id, status=JobStatus.FAILED, error=str(exc))


async def _handle_ingest(job, job_id: str) -> None:
    project_id = job.project_id
    params = (job.result or {})
    async with async_session_factory() as session:
        project = await session.get(Project, project_id)
        if not project:
            await job_manager.update_progress(job_id, status=JobStatus.FAILED, error="Project not found")
            return
    await job_manager.update_progress(job_id, status="DOWNLOADING", progress=5, message="Checking upload" if params.get("source_path") else "Downloading source")
    loop = asyncio.get_event_loop()
    def report(message):
        if job_id in job_manager.cancelled:
            raise InterruptedError("Download cancelled")
        asyncio.run_coroutine_threadsafe(job_manager.update_progress(job_id,message=message),loop).result()
    resolution = (params.get("options") or {}).get("resolution", 1080)
    info = await loop.run_in_executor(None, _ingest_sync, project_id, params.get("source_path"), project.source_url, report, resolution)
    if job_id in job_manager.cancelled:
        return
    async with async_session_factory() as session:
        project = await session.get(Project, project_id)
        if info.get("ok"):
            if job_id in job_manager.cancelled:
                return
            import subprocess
            from app.services.storage import ensure_project_dirs
            thumb = ensure_project_dirs(project_id)["thumbnails"] / "source.jpg"
            image = await asyncio.to_thread(subprocess.run, [settings.FFMPEG_BIN, "-loglevel","error",
                "-y","-ss",str(min(8,info["duration"]*.08)),"-i",info["source_path"],"-frames:v","1","-vf","scale=360:-2",str(thumb)], capture_output=True)
            info["thumbnail"] = image.returncode == 0
            project.source_path = info["source_path"]
            project.source_duration = info["duration"]
            project.source_width = info["width"]
            project.source_height = info["height"]
            project.source_fps = info["fps"]
            project.status = "ingested"
            project.manifest = {**info, "options": params.get("options", {})}
            await session.commit()
            from app.api.analysis import start_analysis
            await start_analysis(project_id)
            await job_manager.update_progress(job_id, status=JobStatus.COMPLETED, progress=100, message="Ingested")
        else:
            project.status = "failed"
            await session.commit()
            await job_manager.update_progress(job_id, status=JobStatus.FAILED, error=info.get("error", "ingestion failed"))


def _ingest_sync(project_id: str, saved_source_path: Optional[str], source_url: Optional[str], report=None, resolution=1080) -> Dict[str, Any]:
    """Synchronous ingestion helper (runs in executor). Handles uploaded files and YouTube URLs."""
    from app.services.ingestion import download_youtube, probe
    if saved_source_path:
        src = Path(saved_source_path)
        if not src.exists():
            return {"ok": False, "error": f"uploaded file missing: {saved_source_path}"}
        try:
            info = probe(src)
        except Exception:
            return {"ok": False, "error": "Cannot read this video. Check the file with a media player and upload again."}
        if not info["width"] or not info["duration"]:
            return {"ok": False, "error": "No playable video stream found"}
        if not info["audio_codec"]:
            return {"ok": False, "error": "Speech ranking requires audio. Choose a video with a spoken soundtrack."}
        return {**info, "ok": True, "source_path": str(src), "duration": info["duration"], "width": info["width"],
                "height": info["height"], "fps": info["fps"]}
    if source_url:
        from app.services.storage import ensure_project_dirs
        clean = sanitize_youtube_url(source_url)
        if not is_youtube_url(clean):
            return {"ok": False, "error": "Only YouTube URLs are supported for URL ingestion"}
        try:
            if not settings.YTDLP_ENABLED:
                return {"ok": False,"error": "YouTube ingestion is disabled in settings"}
            info = download_youtube(clean,ensure_project_dirs(project_id)["source"],report,resolution)
            info["ok"] = True
            return info
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
    return {"ok": False, "error": "No source provided"}
async def _handle_render_clip(job, job_id: str) -> None:
    params = job.result or {}
    clip_id = params["clip_id"]
    project_id = params["project_id"]
    async with async_session_factory() as session:
        from sqlalchemy import select
        from app.db.models import Clip, Project
        res = await session.execute(select(Clip).where(Clip.id == clip_id))
        clip = res.scalar_one_or_none()
        if not clip:
            await job_manager.update_progress(job_id, status=JobStatus.FAILED, error="Clip not found")
            return
        settings_clip = clip.settings or {}
        start, end = clip.start_time, clip.end_time
        # Fetch source_path from project
        res2 = await session.execute(select(Project.source_path).where(Project.id == project_id))
        source_path = res2.scalar_one_or_none()
        
        # CRITICAL: Validate source_path exists before attempting render
        if not source_path:
            error_msg = f"Project {project_id[:8]} has no source_path - ingestion may have failed"
            logger.error("render.no_source", extra={"project_id": project_id, "clip_id": clip_id})
            await job_manager.update_progress(job_id, status=JobStatus.FAILED, error=error_msg)
            async with async_session_factory() as s2:
                c2 = await s2.get(Clip, clip_id)
                if c2:
                    c2.status = "failed"
                    c2.error = error_msg
                    await s2.commit()
            return
        
        source_path_obj = Path(source_path)
        if not source_path_obj.exists():
            error_msg = f"Source file not found: {source_path}"
            logger.error("render.source_missing", extra={"source_path": source_path})
            await job_manager.update_progress(job_id, status=JobStatus.FAILED, error=error_msg)
            async with async_session_factory() as s2:
                c2 = await s2.get(Clip, clip_id)
                if c2:
                    c2.status = "failed"
                    c2.error = error_msg
                    await s2.commit()
            return

    async def progress(pct: int, msg: str) -> None:
        await job_manager.update_progress(job_id, status="RENDERING", progress=min(pct,99), message=msg)
        async with async_session_factory() as s2:
            c2 = await s2.get(Clip, clip_id)
            if c2:
                c2.status = "rendering"
                await s2.commit()

    loop = asyncio.get_running_loop()
    def report(pct, message):
        asyncio.run_coroutine_threadsafe(progress(pct, message), loop).result()

    segments = settings_clip.get("caption_segments")
    if segments and "words" not in segments[0]:
        segments = [dict(w, words=[w]) for w in segments]
    folder = Path(settings.DATA_DIR) / "projects" / project_id / "transcripts"
    edited = folder / "words_edited.json"
    transcript = edited if edited.exists() else folder / "words.json"
    if "edited_words" in settings_clip:
        segments = [{"start": w["start"], "end": w["end"], "words": [w]}
                    for w in settings_clip["edited_words"] if w["end"] > start and w["start"] < end]
    elif transcript.exists() and (edited.exists() or not segments):
        words = [w for w in json.loads(transcript.read_text(encoding="utf8"))["words"]
                 if w["end"] > start and w["start"] < end]
        segments = [{"start": w["start"], "end": w["end"], "words": [w]} for w in words]

    timeline = settings_clip.get("studio")
    if timeline:
        from app.services.studio import Edit
        timeline = Edit.model_validate(timeline)
        segments = [{"start":start+l.a,"end":start+l.b,"words":[{"word":l.text}]}
                    for l in sorted(timeline.layers,key=lambda l:l.a) if l.kind=="caption" and l.text.strip()]
    if segments:
        def stamp(seconds):
            ms = round(max(0, seconds - start) * 1000)
            return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"
        lines = []
        for seg in segments:
            text = " ".join(w["word"].strip() for w in seg["words"])
            lines.append(f"{len(lines)+1}\n{stamp(seg['start'])} --> {stamp(seg['end'] if timeline else min(end,seg['end']))}\n{text}\n")
        subtitles = "\n".join(lines)

    if timeline:
        from app.services.studio import render
        result = await asyncio.to_thread(render,timeline,project_id,clip.id,source_path_obj,
            start,end,clip.width,clip.height,clip.fps,report,lambda: job_id in job_manager.cancelled)
    else:
        result = await asyncio.to_thread(render_clip,
        project_id=project_id,
        clip_id=clip.id,
        source_path=source_path_obj,
        start=start,
        end=end,
        width=clip.width,
        height=clip.height,
        fps=clip.fps,
        reframe_mode=settings_clip.get("reframe_mode", "auto"),
        caption_segments=segments,
        caption_style=settings_clip.get("caption_style", "clean-minimal"),
        crop_x=settings_clip.get("crop_x"),
        crop_y=settings_clip.get("crop_y"),
        burn_captions=settings_clip.get("burn_captions", True),
        intro=settings_clip.get("intro", False),
        options=settings_clip,
        cancelled=lambda: job_id in job_manager.cancelled,
        progress_cb=report,
    )
    async with async_session_factory() as session:
        clip = await session.get(Clip, clip.id)
        if job_id in job_manager.cancelled:
            clip.status = "cancelled"
            await session.commit()
            return
        if result.ok:
            clip.error = None
            if segments:
                from app.services.storage import atomic_write_bytes
                atomic_write_bytes(Path(result.output_path).with_suffix(".srt"),subtitles.encode("utf8"))
            from app.services.exports import folder,publish
            from app.db.models import Candidate
            project=await session.get(Project,project_id)
            candidate=await session.get(Candidate,clip.candidate_id) if clip.candidate_id else None
            directory=folder(project_id,project.name)
            published=await asyncio.to_thread(publish,directory,clip,candidate,Path(result.output_path),bool(segments))
            clip.status = "rendered"
            clip.output_path = str(published)
            await session.commit()
            await job_manager.update_progress(job_id, status=JobStatus.COMPLETED, progress=100, message="Rendered")
        else:
            clip.status = "failed"
            clip.error = result.error
            await session.commit()
            await job_manager.update_progress(job_id, status=JobStatus.FAILED, error=result.error or "render failed")


def _source_path_of(project_id: str) -> str:
    import asyncio
    from app.core.config import get_settings
    from app.db.session import async_session_factory
    from sqlalchemy import select
    from app.db.models import Project

    async def _get() -> str:
        async with async_session_factory() as session:
            result = await session.execute(select(Project.source_path).where(Project.id == project_id))
            row = result.scalar_one_or_none()
            return row or ""

    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(_get())
