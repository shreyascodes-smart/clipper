"""Job routes: status, list, cancel, WebSocket progress."""
from typing import Optional

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.db.models import Job
from app.db.session import async_session_factory
from app.services.jobs import job_manager
from app.schemas.job import JobOut

router = APIRouter()


@router.get("/jobs")
async def list_jobs(project_id: Optional[str] = None):
    async with async_session_factory() as session:
        q = select(Job).order_by(Job.created_at.desc())
        if project_id:
            q = q.where(Job.project_id == project_id)
        rows = (await session.execute(q)).scalars().all()
    return [JobOut.model_validate(r) for r in rows]


@router.get("/jobs/{job_id}")
async def get_job(job_id: str):
    job = await job_manager.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobOut.model_validate(job)


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(job_id: str):
    ok = await job_manager.cancel(job_id)
    if not ok:
        raise HTTPException(status_code=400, detail="Job cannot be cancelled")
    job = await job_manager.get(job_id)
    if job.type == "RENDER_CLIP":
        from app.db.models import Clip
        async with async_session_factory() as session:
            clip = await session.get(Clip, job.result["clip_id"])
            if clip:
                clip.status = "cancelled"
                await session.commit()
    return {"status": "cancelling"}


@router.websocket("/ws/jobs/{job_id}")
async def ws_job(websocket: WebSocket, job_id: str):
    await websocket.accept()
    try:
        while True:
            job = await job_manager.get(job_id)
            if not job:
                await websocket.send_json({"error": "not found"})
                break
            payload = {
                "id": job.id,
                "status": job.status,
                "progress": job.progress,
                "message": job.message,
                "error": job.error,
            }
            await websocket.send_json(payload)
            from app.db.models import JobStatus
            if job.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED):
                break
            # Wait for a status change, but keep the socket alive with a ping.
            # wait() returns True when job_manager signals an update; timeout keeps
            # the connection alive so clients don't drop on idle.
            updated = await job_manager.wait(job_id, timeout=25.0)
            if not updated:
                try:
                    await websocket.send_json({"type": "ping"})
                except Exception:
                    break
    except WebSocketDisconnect:
        pass


@router.post("/jobs/{job_id}/retry")
async def retry_job(job_id: str):
    if job_id in job_manager.active:
        raise HTTPException(409,"Worker is releasing resources. Retry after it finishes.")
    from sqlalchemy import update
    from app.db.models import JobStatus
    async with async_session_factory() as session:
        result = await session.execute(update(Job).where(
            Job.id == job_id, Job.status.in_([JobStatus.FAILED, JobStatus.CANCELLED])
        ).values(status=JobStatus.QUEUED, error=None, progress=0, message="Retry queued"))
        if not result.rowcount:
            raise HTTPException(409, "Only failed or cancelled jobs can be retried")
        await session.commit()
    job_manager.cancelled.discard(job_id)
    return {"job_id": job_id, "status": "QUEUED"}
