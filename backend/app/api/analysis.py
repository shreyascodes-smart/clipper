"""Analysis routes: transcribe, segment, rank candidate moments."""
import asyncio
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import Candidate, Project
from app.db.session import async_session_factory
from app.schemas.candidate import CandidateOut, SegmentRequest
from app.services.jobs import JobManager
from app.services.rendering import face_positions, smooth_crop_path
from app.services.segmentation import generate_candidates
from app.services.storage import load_manifest
from app.services.transcription import Transcriber

router = APIRouter()
settings = get_settings()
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
        # Run heavy CPU work off the event loop so the API stays responsive
        result = await loop.run_in_executor(None, transcriber.transcribe, Path(project.source_path), project_id)
        await job_manager.update_progress(job_id, status="ANALYZING", progress=55, message="Detecting scenes")
        words = result["words"]
        scene_times: list = []
        try:
            positions_raw = await loop.run_in_executor(
                None, face_positions, Path(project.source_path), 0, project.source_duration or 0
            )
            scene_times = [p[0] for p in smooth_crop_path(positions_raw)]
        except Exception:
            scene_times = []
        await job_manager.update_progress(job_id, status="RANKING", progress=75, message="Ranking candidate moments")
        cfg = (load_manifest(project_id) or {}).get("segmentation", {})
        weights = cfg.get("weights")
        candidates = generate_candidates(
            words,
            scene_times=scene_times,
            min_duration=(req.target_min_duration if req else 15.0),
            max_duration=(req.target_max_duration if req else 60.0),
            min_score=(req.min_score if req else 50.0),
            max_candidates=(req.max_candidates if req else 10),
            weights=weights,
        )
        async with async_session_factory() as session:
            for c in candidates:
                session.add(Candidate(
                    id=uuid.uuid4().hex,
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
        await job_manager.update_progress(job_id, status="COMPLETED", progress=100, message="Analysis complete")
        transcriber.unload()
    except Exception as exc:  # noqa
        await job_manager.update_progress(job_id, status="FAILED", error=str(exc))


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
