"""Persistent job manager backed by SQLite. Status machine: QUEUED ... CANCELLED."""
import asyncio
import time
from datetime import datetime
from typing import Callable, Dict, List, Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.models import Job, JobStatus
from app.db.session import async_session_factory

setup_logging()
import logging
logger = logging.getLogger("clippers.jobs")

settings = get_settings()


class JobManager:
    cancelled = set()
    active = set()
    def __init__(self) -> None:
        self._jobs: Dict[str, asyncio.Event] = {}
        self._lock = asyncio.Lock()

    def _session(self):
        return async_session_factory()

    async def create(
        self,
        job_id: str,
        type_: str,
        project_id: Optional[str] = None,
        total: int = 100,
        result: Optional[dict] = None,
    ) -> Job:
        async with self._session() as session:
            job = Job(
                id=job_id,
                project_id=project_id,
                type=type_,
                status=JobStatus.QUEUED,
                progress=0,
                total=total,
                result=result,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
            )
            session.add(job)
            await session.commit()
            await session.refresh(job)
        async with self._lock:
            self._jobs[job_id] = asyncio.Event()
        logger.info("job.created", extra={"job_id": job_id, "type": type_})
        return job

    async def get(self, job_id: str) -> Optional[Job]:
        async with self._session() as session:
            result = await session.execute(select(Job).where(Job.id == job_id))
            return result.scalar_one_or_none()

    async def list_by_project(self, project_id: str) -> List[Job]:
        async with self._session() as session:
            result = await session.execute(
                select(Job)
                .where(Job.project_id == project_id)
                .order_by(Job.created_at.desc())
            )
            return list(result.scalars().all())

    async def update_progress(
        self,
        job_id: str,
        status: Optional[JobStatus] = None,
        progress: Optional[int] = None,
        message: Optional[str] = None,
        error: Optional[str] = None,
        result: Optional[dict] = None,
    ) -> Optional[Job]:
        async with self._session() as session:
            job = await session.get(Job, job_id)
            if not job:
                return None
            if job.status == JobStatus.CANCELLED:
                return job
            if status is not None:
                job.status = status
            if progress is not None:
                job.progress = max(0, min(100, progress))
            if message is not None:
                job.message = message
            if error is not None:
                job.error = error
            if result is not None:
                job.result = result
            job.updated_at = datetime.utcnow()
            await session.commit()
            await session.refresh(job)
        async with self._lock:
            ev = self._jobs.get(job_id)
            if ev:
                ev.set()
        logger.info(
            "job.updated",
            extra={"job_id": job_id, "status": job.status, "progress": job.progress},
        )
        return job

    async def cancel(self, job_id: str) -> bool:
        job = await self.get(job_id)
        if not job:
            return False
        if job.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED):
            return False
        if job_id in self.active:
            self.cancelled.add(job_id)
        await self.update_progress(job_id, status=JobStatus.CANCELLED, message="Cancelled by user")
        return True

    async def wait(self, job_id: str, timeout: Optional[float] = None) -> bool:
        async with self._lock:
            ev = self._jobs.get(job_id)
        if not ev:
            return False
        try:
            return await asyncio.wait_for(ev.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            return False

    @staticmethod
    def active_terminal(status: JobStatus) -> bool:
        return status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED)


job_manager = JobManager()
