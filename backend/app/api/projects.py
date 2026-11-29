"""Project routes: create, list, get, ingest source."""
import uuid
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import Project
from app.db.session import async_session_factory
from app.schemas.project import ProjectCreate, ProjectOut, ProjectUpdate
from app.services.ingestion import ingest_source_async, sanitize_youtube_url, is_youtube_url
from app.services.jobs import JobManager
from app.services.storage import ensure_project_dirs, save_manifest, unique_id

router = APIRouter()
settings = get_settings()
job_manager = JobManager()


@router.get("/projects")
async def list_projects():
    async with async_session_factory() as session:
        result = await session.execute(select(Project).order_by(Project.created_at.desc()))
        projects = result.scalars().all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "source_url": p.source_url,
            "status": p.status,
            "source_duration": p.source_duration,
            "source_width": p.source_width,
            "source_height": p.source_height,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        }
        for p in projects
    ]


@router.post("/projects")
async def create_project(
    background_tasks: BackgroundTasks,
    name: str = Form(...),
    source_url: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
):
    project_id = unique_id()
    # Sanitize YouTube URL immediately so clean copy is persisted
    if source_url:
        source_url = sanitize_youtube_url(source_url)
        if not is_youtube_url(source_url):
            raise HTTPException(status_code=400, detail="Only YouTube URLs are supported for URL ingestion")
    file_bytes = None
    filename = None
    if file:
        file_bytes = await file.read()
        filename = file.filename

    async with async_session_factory() as session:
        project = Project(
            id=project_id,
            name=name,
            source_url=source_url,
            status="ingesting",
        )
        session.add(project)
        await session.commit()
        await session.refresh(project)

    async def run_ingest():
        job_id = unique_id()
        await job_manager.create(job_id, "INGEST", project_id=project_id)
        try:
            if source_url:
                info = await ingest_source_async(project_id, source_url, None, None)
            else:
                info = ingest_source(project_id, None, file_bytes, filename)
            async with async_session_factory() as session:
                proj = await session.get(Project, project_id)
                proj.source_path = info["source_path"]
                proj.source_duration = info["duration"]
                proj.source_width = info["width"]
                proj.source_height = info["height"]
                proj.source_fps = info["fps"]
                proj.status = "ingested"
                proj.manifest = info
                await session.commit()
            await job_manager.update_progress(job_id, status="COMPLETED", progress=100, message="Ingested")
        except Exception as exc:  # noqa
            async with async_session_factory() as session:
                proj = await session.get(Project, project_id)
                proj.status = "failed"
                await session.commit()
            await job_manager.update_progress(job_id, status="FAILED", error=str(exc))

    background_tasks.add_task(run_ingest)
    return {"id": project_id, "name": name, "status": "ingesting", "job_started": True}


@router.get("/projects/{project_id}")
async def get_project(project_id: str):
    async with async_session_factory() as session:
        project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return ProjectOut.model_validate(project)
