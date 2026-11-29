"""Clip routes: create render jobs (single or batch), list, update."""
import uuid
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import Clip, Candidate, JobStatus, Project
from app.db.session import async_session_factory
from app.services.jobs import job_manager

router = APIRouter()
settings = get_settings()


class ClipCreate(BaseModel):
    project_id: str
    candidate_id: Optional[str] = None
    start_time: float
    end_time: float
    width: int = 1080
    height: int = 1920
    fps: int = 30
    settings: Optional[dict] = None


class ClipOut(BaseModel):
    id: str
    project_id: str
    candidate_id: Optional[str]
    start_time: float
    end_time: float
    duration: float
    width: int
    height: int
    fps: int
    output_path: Optional[str]
    status: str
    error: Optional[str]
    settings: Optional[dict]

    class Config:
        from_attributes = True


class BatchCreate(BaseModel):
    project_id: str
    candidate_ids: List[str]
    width: int = 1080
    height: int = 1920
    fps: int = 30


@router.post("/clips")
async def create_clip(payload: ClipCreate):
    async with async_session_factory() as session:
        project = await session.get(Project, payload.project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        clip = Clip(
            id=uuid.uuid4().hex,
            project_id=payload.project_id,
            candidate_id=payload.candidate_id,
            start_time=payload.start_time,
            end_time=payload.end_time,
            duration=round(payload.end_time - payload.start_time, 3),
            width=payload.width,
            height=payload.height,
            fps=payload.fps,
            status="pending",
            settings=payload.settings,
        )
        session.add(clip)
        await session.commit()
        await session.refresh(clip)
        job_id = uuid.uuid4().hex
        await job_manager.create(
            job_id, "RENDER_CLIP", project_id=payload.project_id, total=100,
            result={"clip_id": clip.id, "project_id": payload.project_id},
        )
    return {"clip_id": clip.id, "job_id": job_id, "status": "QUEUED"}


@router.post("/clips/batch")
async def create_clips_batch(payload: BatchCreate):
    async with async_session_factory() as session:
        project = await session.get(Project, payload.project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        created = []
        for cand_id in payload.candidate_ids:
            cand = await session.get(Candidate, cand_id)
            if not cand or cand.project_id != payload.project_id:
                continue
            clip = Clip(
                id=uuid.uuid4().hex,
                project_id=payload.project_id,
                candidate_id=cand_id,
                start_time=cand.start_time,
                end_time=cand.end_time,
                duration=round(cand.end_time - cand.start_time, 3),
                width=payload.width,
                height=payload.height,
                fps=payload.fps,
                status="pending",
            )
            session.add(clip)
            await session.flush()
            created.append({"clip_id": clip.id, "candidate_id": cand_id, "start": clip.start_time, "end": clip.end_time})
        await session.commit()

    # Create render jobs after clips are committed (avoids SQLite lock contention)
    for c in created:
        job_id = uuid.uuid4().hex
        await job_manager.create(
            job_id, "RENDER_CLIP", project_id=payload.project_id, total=100,
            result={"clip_id": c["clip_id"], "project_id": payload.project_id},
        )
    return {"created": created, "count": len(created)}


@router.get("/clips")
async def list_clips(project_id: Optional[str] = None):
    async with async_session_factory() as session:
        q = select(Clip)
        if project_id:
            q = q.where(Clip.project_id == project_id)
        q = q.order_by(Clip.created_at.desc())
        rows = (await session.execute(q)).scalars().all()
    return [ClipOut.model_validate(r) for r in rows]


@router.get("/clips/{clip_id}")
async def get_clip(clip_id: str):
    async with async_session_factory() as session:
        clip = await session.get(Clip, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    return ClipOut.model_validate(clip)


@router.patch("/clips/{clip_id}")
async def update_clip(clip_id: str, payload: dict):
    async with async_session_factory() as session:
        clip = await session.get(Clip, clip_id)
        if not clip:
            raise HTTPException(status_code=404, detail="Clip not found")
        for key in ("start_time", "end_time", "width", "height", "fps", "settings"):
            if key in payload:
                setattr(clip, key, payload[key])
        if "start_time" in payload or "end_time" in payload:
            clip.duration = round(clip.end_time - clip.start_time, 3)
        await session.commit()
        await session.refresh(clip)
    return ClipOut.model_validate(clip)


@router.post("/clips/{clip_id}/rerender")
async def rerender_clip(clip_id: str):
    """Re-render an existing clip in place (no duplicate clip record)."""
    import uuid
    async with async_session_factory() as session:
        clip = await session.get(Clip, clip_id)
        if not clip:
            raise HTTPException(status_code=404, detail="Clip not found")
        project_id = clip.project_id
        clip.status = "queued"
        clip.error = None
        await session.commit()
    job_id = uuid.uuid4().hex
    await job_manager.create(
        job_id, "RENDER_CLIP", project_id=project_id, total=100,
        result={"clip_id": clip_id, "project_id": project_id},
    )
    return {"clip_id": clip_id, "job_id": job_id, "status": "QUEUED"}
