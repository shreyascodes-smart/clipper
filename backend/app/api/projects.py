"""Project routes: create, list, get, ingest source."""
from app.services.story import Preference
import uuid
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import Project
from app.db.session import async_session_factory
from app.schemas.project import ProjectCreate, ProjectOut, ProjectUpdate
from app.services.ingestion import ingest_source_async, sanitize_youtube_url, is_youtube_url, save_upload
from app.services.storage import ensure_project_dirs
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
    name: str = Form(...),
    source_url: Optional[str] = Form(None),
    style: str = Form("auto"),
    focus: str = Form("", max_length=300),
    preference: Preference = Form("balanced"),
    finish: str = Form("natural"),
    looks: str = Form("",max_length=100),
    graphic: str = Form("match"),
    variants: bool = Form(False),
    depth: str = Form("off"),
    zoom: str = Form("off"),
    layout: str = Form("preset"),
    typeface: str = Form("book"),
    interpolation: str = Form("off"),
    fast: bool = Form(True),
    auto_device: bool = Form(True),
    duration: Optional[float] = Form(None, gt=0),
    language: Optional[str] = Form(None),
    model: Optional[str] = Form(None),
    count: int = Form(3, ge=1),
    resolution: int = Form(1080),
    aspect: str = Form("9:16"),
    intro: bool = Form(False),
    captions: bool = Form(True),
    file: Optional[UploadFile] = File(None),
):
    if style not in ("auto","impact","story","classic","podcast"):
        raise HTTPException(400,"Unsupported editing style")
    if language not in (None,"en","hi") or model not in (None,"tiny","base","small","medium"):
        raise HTTPException(400, "Unsupported speech model or language")
    if resolution not in (720,1080,1440) or aspect not in ("9:16","16:9","1:1"):
        raise HTTPException(400, "Unsupported resolution or aspect ratio")
    if file and source_url:
        raise HTTPException(400, "Use one source at a time")
    project_id = unique_id()
    # Sanitize YouTube URL immediately so clean copy is persisted
    if source_url:
        source_url = sanitize_youtube_url(source_url)
        if not is_youtube_url(source_url):
            raise HTTPException(status_code=400, detail="Only YouTube URLs are supported for URL ingestion")

    # Persist an uploaded file synchronously (fast write) and record its path for the worker.
    saved_source_path = None
    if file:
        from app.services.ingestion import save_upload
        from app.services.storage import ensure_project_dirs
        from pathlib import Path
        dirs = ensure_project_dirs(project_id)
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in {".mp4", ".mov", ".webm", ".mkv"}:
            raise HTTPException(400, "Choose MP4, MOV, MKV or WebM")
        target = dirs["source"] / ("source" + suffix)
        with target.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                out.write(chunk)
        saved_source_path = str(target)
    elif not source_url:
        raise HTTPException(400, "Choose a video or enter a YouTube URL")

    from app.services.exports import folder
    name = folder(project_id,name).name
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

    # Single dispatch mechanism: enqueue an INGEST job; the worker processes it.
    from app.services.jobs import job_manager as _jm
    job_id = unique_id()
    await _jm.create(
        job_id, "INGEST", project_id=project_id,
        result={"source_path": saved_source_path, "options": {"preference":preference,"looks":looks,"graphic":graphic,"variants":variants,"layout":layout,"typeface":typeface,"interpolation":interpolation,"depth":depth,"zoom":zoom,"focus":focus,"finish":finish,"fast": fast, "auto_device": auto_device, "style": style, "duration": duration, "language": language, "model": model, "count": count, "resolution": resolution,
                "aspect": aspect, "captions": captions, "intro": intro}},
    )
    return {"id": project_id, "name": name, "status": "ingesting", "job_started": True, "job_id": job_id}


@router.get("/projects/{project_id}")
async def get_project(project_id: str):
    async with async_session_factory() as session:
        project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return ProjectOut.model_validate(project)


@router.post("/projects/{project_id}/transcripts/words")
async def save_word_transcript(project_id: str, words: list[dict]):
    """Save edited word-level transcript for a project."""
    import json
    from pathlib import Path
    
    async with async_session_factory() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
    
    # Save to data/projects/{project_id}/transcripts/words_edited.json
    dirs = ensure_project_dirs(project_id)
    transcript_file = dirs["transcripts"] / "words_edited.json"
    transcript_file.parent.mkdir(parents=True, exist_ok=True)
    
    with transcript_file.open("w", encoding="utf-8") as f:
        json.dump({"words": words}, f, indent=2, ensure_ascii=False)
    
    return {"ok": True, "saved": len(words), "path": str(transcript_file)}
