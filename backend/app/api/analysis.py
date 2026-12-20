"""Analysis routes: transcribe, segment, rank candidate moments."""
import asyncio
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import Candidate, Project, Job, JobStatus
from app.db.session import async_session_factory
from app.schemas.candidate import CandidateOut, SegmentRequest
from app.services.jobs import JobManager
from app.services.rendering import face_positions, smooth_crop_path
from app.services.segmentation import generate_candidates
from app.services.storage import load_manifest
from app.services.transcription import Transcriber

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


async def run_analysis_pipeline(job_id: str, project_id: str, req: Optional[SegmentRequest] = None):
    loop = asyncio.get_event_loop()
    try:
        await job_manager.update_progress(job_id, status="TRANSCRIBING", progress=10, message="Transcribing audio")
        async with async_session_factory() as session:
            project = await session.get(Project, project_id)
        options = (project.manifest or {}).get("options", {})
        import time
        started = time.monotonic()
        def report(pct, message):
            if job_id in job_manager.cancelled:
                raise InterruptedError("Analysis cancelled")
            elapsed = time.monotonic()-started
            if 15<=pct<100 and elapsed>10:
                message += f" · about {round(elapsed*(100-pct)/pct)}s of transcription left"
            asyncio.run_coroutine_threadsafe(job_manager.update_progress(job_id,
                progress=min(54,10+int(pct*.44)),message=message),loop).result()
        language = options.get("language")
        model = options.get("model") or ("small" if language=="hi" else settings.WHISPER_MODEL)
        params = dict(progress=report, model_name=model, language=language)
        try:
            result = await asyncio.to_thread(transcriber.transcribe, Path(project.source_path), project_id, **params)
        except InterruptedError:
            return
        except Exception:
            if settings.WHISPER_DEVICE == "cpu":
                raise
            transcriber.unload()
            await job_manager.update_progress(job_id, message="Retrying transcription on CPU")
            result = await asyncio.to_thread(transcriber.transcribe, Path(project.source_path), project_id, device="cpu", compute_type="int8", **params)
        await job_manager.update_progress(job_id, status="ANALYZING", progress=55, message="Sampling faces for ranking")
        words = result["words"]
        scene_times: list = []
        try:
            positions_raw = await loop.run_in_executor(
                None, face_positions, Path(project.source_path), 0, project.source_duration or 0, max(2, (project.source_duration or 0)/120)
            )
            scene_times = [p[0] for p in smooth_crop_path(positions_raw)]
        except Exception:
            scene_times = []
        await job_manager.update_progress(job_id, status="RANKING", progress=75, message="Ranking candidate moments")
        cfg = (load_manifest(project_id) or {}).get("segmentation", {})
        weights = cfg.get("weights")
        count = options.get("count", 3)
        target = options.get("duration")
        candidates = generate_candidates(
            words,
            scene_times=scene_times,
            min_duration=(req.target_min_duration if req else target*.8 if target else min(12.0, max(0.1, result["duration"] / (count+2)))),
            max_duration=(req.target_max_duration if req else target*1.2 if target else 60.0),
            min_score=(req.min_score if req else 0.0),
            max_candidates=(req.max_candidates if req else max(10, count)),
            weights=weights,
        )
        async with async_session_factory() as session:
            if not candidates:
                raise ValueError("No speech highlights found. Try a longer recording with clear speech.")
            if (await session.get(Job, job_id)).status == JobStatus.CANCELLED:
                return
            ids = []
            for c in candidates:
                existing = await session.scalar(select(Candidate).where(
                    Candidate.project_id == project_id, Candidate.rank == c["rank"]))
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
                    overlap_group=c.get("overlap_group"),
                ))
            project = await session.get(Project, project_id)
            project.status = "analyzed"
            await session.commit()
        from app.api.clips import BatchCreate, create_clips_batch
        short = options.get("resolution", 1080)
        long = short * 16 // 9
        width, height = {"9:16": (short,long), "16:9": (long,short), "1:1": (short,short)}[options.get("aspect","9:16")]
        await create_clips_batch(BatchCreate(project_id=project_id, candidate_ids=ids[:count],
            width=width, height=height, intro=options.get("intro",False), captions=options.get("captions", True)))
        await job_manager.update_progress(job_id, status="COMPLETED", progress=100, message="Analysis complete")
    except Exception as exc:  # noqa
        await job_manager.update_progress(job_id, status="FAILED", error=str(exc))
    finally:
        transcriber.unload()


@router.get("/projects/{project_id}/candidates")
async def list_candidates(project_id: str):
    async with async_session_factory() as session:
        result = await session.execute(
            select(Candidate).where(Candidate.project_id == project_id).order_by(Candidate.rank)
        )
        rows = result.scalars().all()
    return [CandidateOut.model_validate(r) for r in rows]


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
