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
_render_semaphore = asyncio.Semaphore(settings.MAX_CONCURRENT_RENDERS)
_transcription_semaphore = asyncio.Semaphore(1)  # Only 1 transcription at a time to avoid VRAM contention
_worker_task: asyncio.Task | None = None
_stop = asyncio.Event()

# Jobs that failed with a transient error can be retried up to this many times.
MAX_JOB_RETRIES = 3


async def start_worker() -> None:
    global _worker_task
    _stop.clear()
    _worker_task = asyncio.create_task(_loop())
    logger.info("worker.started")


async def stop_worker() -> None:
    _stop.set()
    if _worker_task:
        await _worker_task


async def _loop() -> None:
    while not _stop.is_set():
        job = await _pop_queued()
        if job:
            asyncio.create_task(_dispatch(job))
        else:
            await asyncio.sleep(1.5)


async def _pop_queued():
    async with async_session_factory() as session:
        from sqlalchemy import select
        from app.db.models import Job
        res = await session.execute(
            select(Job).where(Job.status == JobStatus.QUEUED).order_by(Job.created_at.asc()).limit(1)
        )
        return res.scalar_one_or_none()


async def _dispatch(job) -> None:
    job_id = job.id
    try:
        if job.type == "INGEST":
            await _handle_ingest(job, job_id)
        elif job.type == "ANALYZE":
            # Use transcription semaphore for ANALYZE jobs (they include Whisper transcription)
            async with _transcription_semaphore:
                from app.api.analysis import run_analysis_pipeline
                await run_analysis_pipeline(job_id, job.project_id)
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
    await job_manager.update_progress(job_id, status="DOWNLOADING", progress=5, message="Downloading source")
    loop = asyncio.get_event_loop()
    info = await loop.run_in_executor(None, _ingest_sync, project_id, params.get("source_path"), project.source_url)
    async with async_session_factory() as session:
        project = await session.get(Project, project_id)
        if info.get("ok"):
            project.source_path = info["source_path"]
            project.source_duration = info["duration"]
            project.source_width = info["width"]
            project.source_height = info["height"]
            project.source_fps = info["fps"]
            project.status = "ingested"
            project.manifest = info
            await session.commit()
            await job_manager.update_progress(job_id, status=JobStatus.COMPLETED, progress=100, message="Ingested")
        else:
            project.status = "failed"
            await session.commit()
            await job_manager.update_progress(job_id, status=JobStatus.FAILED, error=info.get("error", "ingestion failed"))


def _ingest_sync(project_id: str, saved_source_path: Optional[str], source_url: Optional[str]) -> Dict[str, Any]:
    """Synchronous ingestion helper (runs in executor). Handles uploaded files and YouTube URLs."""
    from app.services.ingestion import ingest_source_async_result, probe
    if saved_source_path:
        src = Path(saved_source_path)
        if not src.exists():
            return {"ok": False, "error": f"uploaded file missing: {saved_source_path}"}
        info = probe(src)
        return {"ok": True, "source_path": str(src), "duration": info["duration"], "width": info["width"],
                "height": info["height"], "fps": info["fps"]}
    if source_url:
        import asyncio
        clean = sanitize_youtube_url(source_url)
        if not is_youtube_url(clean):
            return {"ok": False, "error": "Only YouTube URLs are supported for URL ingestion"}
        try:
            info = asyncio.run(ingest_source_async_result(project_id, clean))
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
        await job_manager.update_progress(job_id, status="RENDERING", progress=pct, message=msg)
        async with async_session_factory() as s2:
            c2 = await s2.get(Clip, clip_id)
            if c2:
                c2.status = "rendering"
                await s2.commit()

    result = render_clip(
        project_id=project_id,
        clip_id=clip.id,
        source_path=source_path_obj,
        start=start,
        end=end,
        width=int(settings_clip.get("width", 1080)),
        height=int(settings_clip.get("height", 1920)),
        fps=int(settings_clip.get("fps", 30)),
        reframe_mode=settings_clip.get("reframe_mode", "auto"),
        caption_segments=settings_clip.get("caption_segments"),
        caption_style=settings_clip.get("caption_style", "clean-minimal"),
        crop_x=settings_clip.get("crop_x"),
        crop_y=settings_clip.get("crop_y"),
        burn_captions=settings_clip.get("burn_captions", True),
        progress_cb=progress,
    )
    async with async_session_factory() as session:
        clip = await session.get(Clip, clip.id)
        if result.ok:
            clip.status = "rendered"
            clip.output_path = result.output_path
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
