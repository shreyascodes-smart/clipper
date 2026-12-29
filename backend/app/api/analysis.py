"""Analysis routes: transcribe, segment, rank candidate moments."""
import asyncio
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Body, Query
from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import Candidate, Project, Job, JobStatus
from app.db.session import async_session_factory
from app.schemas.candidate import CandidateOut, SegmentRequest
from app.services.jobs import JobManager
from app.services.rendering import face_positions, smooth_crop_path
from app.services.segmentation import generate_candidates
from app.services.story import Preference, suggestions
from app.services.storage import load_manifest, project_dir
from app.services.transcription import Transcriber, available_device

router = APIRouter()
settings = get_settings()
analysis_lock = asyncio.Lock()
job_manager = JobManager()
transcriber = Transcriber()


@router.post("/projects/{project_id}/analyze")
async def start_analysis(project_id: str, req: Optional[SegmentRequest] = None):
    async with async_session_factory() as session:
        project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if not project.source_path:
        raise HTTPException(status_code=400, detail="Project source not ingested")

    async with analysis_lock:
        for job in await job_manager.list_by_project(project_id):
            if job.type == "ANALYZE" and job.status not in (JobStatus.FAILED, JobStatus.CANCELLED):
                return {"job_id": job.id, "status": job.status}
        job_id = uuid.uuid4().hex
        await job_manager.create(job_id, "ANALYZE", project_id=project_id, total=100)
    # Single dispatch mechanism: the background worker picks up the QUEUED job.
    # (Do NOT also run run_analysis_pipeline via create_task — that was a competing processor.)
    return {"job_id": job_id, "status": "QUEUED"}


@router.post("/projects/{project_id}/recut")
async def recut(project_id: str, style: str, focus: str = Body("",embed=True,max_length=300), finish: str = "speaker-cut",
                depth: str = "off", zoom: str = "off", layout: str = "center",
                typeface: str = "condensed", interpolation: str = "off",
                count: Optional[int] = Query(None,ge=1,le=20),
                looks: str = "", graphic: str = "match", variants: bool = False, preference: Preference = "balanced"):
    if style not in {"auto","impact","story","classic","podcast"}:
        raise HTTPException(400,"Unknown editing style")
    async with analysis_lock:
        async with async_session_factory() as session:
            project = await session.get(Project,project_id)
        if not project or not (project_dir(project_id)/"transcripts"/"words.json").is_file():
            raise HTTPException(409,"Transcription must finish first")
        for job in await job_manager.list_by_project(project_id):
            if job.status not in (JobStatus.COMPLETED,JobStatus.FAILED,JobStatus.CANCELLED):
                raise HTTPException(409,"Wait for the current batch to finish")
        job = await job_manager.create(uuid.uuid4().hex,"ANALYZE",project_id=project_id,
            result={"recut":style,"preference":preference,"focus":focus,"finish":finish,"depth":depth,"zoom":zoom,
                    "looks":looks,"graphic":graphic,"variants":variants,
                    "layout":layout,"typeface":typeface,"interpolation":interpolation,
                    **({"count":count} if count else {})})
        return {"job_id":job.id}


async def run_analysis_pipeline(job_id: str, project_id: str, req: Optional[SegmentRequest] = None, recut_style=None, edits=None):
    loop = asyncio.get_event_loop()
    try:
        await job_manager.update_progress(job_id, status="ANALYZING" if recut_style else "TRANSCRIBING", progress=10, message="Reusing saved words" if recut_style else "Transcribing audio")
        async with async_session_factory() as session:
            project = await session.get(Project, project_id)
        options = (project.manifest or {}).get("options", {})
        if recut_style:
            import json
            options = {**options,**(edits or {}),"style":recut_style,"duration":None,"intro":False}
            folder = project_dir(project_id)/"transcripts"
            saved = folder/"words_edited.json" if (folder/"words_edited.json").exists() else folder/"words.json"
            result = await asyncio.to_thread(lambda: json.loads(saved.read_text(encoding="utf8")))
        else:
            import time
            started = time.monotonic()
            last_report = -1
            def report(pct, message):
                nonlocal last_report
                if job_id in job_manager.cancelled:
                    raise InterruptedError("Analysis cancelled")
                if pct>2 and pct<100 and time.monotonic()-last_report<.75:
                    return
                last_report = time.monotonic()
                elapsed = last_report-started
                if 15<=pct<100 and elapsed>10:
                    message += f" · about {round(elapsed*(100-pct)/pct)}s of transcription left"
                asyncio.run_coroutine_threadsafe(job_manager.update_progress(job_id,
                    progress=min(54,10+int(pct*.44)),message=message),loop).result()
            language = options.get("language")
            model = options.get("model") or ("small" if language=="hi" else settings.WHISPER_MODEL)
            fast = options.get("fast",True) and language!="hi"
            device = available_device() if options.get("auto_device",True) else settings.WHISPER_DEVICE
            params = dict(progress=report, model_name=model, language=language,fast=fast)
            try:
                result = await asyncio.to_thread(transcriber.transcribe, Path(project.source_path), project_id, device=device, compute_type="float16" if device=="cuda" else "int8", **params)
            except InterruptedError:
                return
            except Exception:
                if device == "cpu":
                    raise
                transcriber.unload()
                await job_manager.update_progress(job_id, message="Retrying transcription on CPU")
                result = await asyncio.to_thread(transcriber.transcribe, Path(project.source_path), project_id, device="cpu", compute_type="int8", **params)
            transcriber.unload()
        await job_manager.update_progress(job_id, status="ANALYZING", progress=55, message="Sampling faces for ranking")
        words = result["words"]
        scene_times: list = []
        try:
            positions_raw = await loop.run_in_executor(
                None, face_positions, Path(project.source_path), 0, project.source_duration or 0, max(5, (project.source_duration or 0)/32)
            )
            scene_times = [p[0] for p in smooth_crop_path(positions_raw)]
        except Exception:
            scene_times = []
        await job_manager.update_progress(job_id, status="RANKING", progress=75, message="Ranking complete thoughts and checking speech boundaries")
        cfg = (load_manifest(project_id) or {}).get("segmentation", {})
        weights = cfg.get("weights")
        count = options.get("count", 3)
        target = options.get("duration")
        candidates = await asyncio.to_thread(generate_candidates,
            words,
            scene_times=scene_times,
            audio_path=project_dir(project_id)/"audio"/"mono_16k.wav",
            min_duration=(req.target_min_duration if req else target*.8 if target else min(12.0, max(0.1, (project.source_duration or result.get("duration",0)) / (count+2)))),
            max_duration=(req.target_max_duration if req else target*1.2 if target else 60.0),
            min_score=(req.min_score if req else 0.0),
            max_candidates=(req.max_candidates if req else max(10, count)),
            weights=weights,
            focus=options.get("focus",""),
            preference=options.get("preference","balanced"),
            style=options.get("style","auto"), custom=bool(target or req),
        )
        async with async_session_factory() as session:
            if not candidates:
                raise ValueError("No speech highlights found. Try a longer recording with clear speech.")
            if (await session.get(Job, job_id)).status == JobStatus.CANCELLED:
                return
            ids = []
            for c in candidates:
                import hashlib
                identity = ("3.5A",options.get("finish"),c["explanation"])
                if options.get("looks"):
                    identity += tuple(options.get(k) for k in ("looks","graphic","variants"))
                identity += tuple(options.get(k) for k in ("layout","typeface","interpolation"))
                if options.get("depth","off")!="off" or options.get("zoom","off")!="off":
                    identity += (options.get("depth"),options.get("zoom"))
                if options.get("finish") in ("editorial","cinema","cinema-dry"):
                    identity += (c.get("topic"),)
                key = hashlib.sha256(str(identity).encode()).hexdigest()[:16]
                version = "v4" if options.get("finish")=="editorial" else "v3"
                group = f"{version}-{key}-{options.get('style','auto')}-{c['rank']}"
                existing = await session.scalar(select(Candidate).where(
                    Candidate.project_id == project_id, Candidate.overlap_group == group,
                    Candidate.start_time == c["start_time"], Candidate.end_time == c["end_time"]))
                if existing:
                    ids.append(existing.id)
                    continue
                ids.append(uuid.uuid4().hex)
                session.add(Candidate(
                    id=ids[-1],
                    project_id=project_id,
                    start_time=c["start_time"],
                    end_time=c["end_time"],
                    duration=c["duration"],
                    score=c["score"],
                    rank=c["rank"],
                    title=c.get("title"),
                    hook=c.get("hook"),
                    explanation=c.get("explanation"),
                    transcript_excerpt=c.get("transcript_excerpt"),
                    topic=c.get("topic"),
                    tone=c.get("tone"),
                    factor_scores=c.get("factor_scores"),
                    overlap_group=group,
                ))
            project = await session.get(Project, project_id)
            project.status = "analyzed"
            await session.commit()
        from app.api.clips import BatchCreate, create_clips_batch
        short = options.get("resolution", 1080)
        long = short * 16 // 9
        width, height = {"9:16": (short,long), "16:9": (long,short), "1:1": (short,short)}[options.get("aspect","9:16")]
        await create_clips_batch(BatchCreate(project_id=project_id, candidate_ids=ids[:count],
            looks=options.get("looks",""),graphic=options.get("graphic","match"),variants=options.get("variants",False),
            finish=options.get("finish","natural"),
            depth=options.get("depth","off"),zoom=options.get("zoom","off"),
            layout=options.get("layout","preset"),typeface=options.get("typeface","book"),
            interpolation=options.get("interpolation","off"),
            width=width, height=height, style=options.get("style","auto"), intro=options.get("intro",False), captions=options.get("captions", True)))
        await job_manager.update_progress(job_id, status="COMPLETED", progress=100, message="Analysis complete")
    except Exception as exc:  # noqa
        await job_manager.update_progress(job_id, status="FAILED", error=str(exc))
    finally:
        transcriber.unload()


@router.get("/projects/{project_id}/candidates")
async def list_candidates(project_id: str):
    async with async_session_factory() as session:
        result = await session.execute(
            select(Candidate).where(Candidate.project_id == project_id).order_by(Candidate.rank,Candidate.created_at.desc())
        )
        rows = result.scalars().all()
    results = [CandidateOut.model_validate(r) for r in rows]
    from app.services.moments import takeaway
    for row in results:
        row.alternate_hooks=suggestions(row.transcript_excerpt,row.hook,row.topic)
        if "question and response" in (row.explanation or "") and row.transcript_excerpt:
            answer = row.transcript_excerpt.removeprefix(row.hook or "").strip()
            row.topic = takeaway(answer,row.topic)
    return results


@router.patch("/projects/{project_id}/candidates/{candidate_id}")
async def update_candidate(project_id: str, candidate_id: str, payload: dict):
    async with async_session_factory() as session:
        cand = await session.get(Candidate, candidate_id)
        if not cand or cand.project_id != project_id:
            raise HTTPException(status_code=404, detail="Candidate not found")
        for key in ("title", "hook", "explanation", "start_time", "end_time", "rejected", "selected", "transcript_excerpt"):
            if key in payload:
                setattr(cand, key, payload[key])
        if "start_time" in payload or "end_time" in payload:
            cand.duration = round(cand.end_time - cand.start_time, 3)
        await session.commit()
        await session.refresh(cand)
    return CandidateOut.model_validate(cand)
