"""Clip routes: create render jobs (single or batch), list, update."""
import uuid
import asyncio
import hashlib
from pathlib import Path
from fastapi import UploadFile
from app.services import studio
from app.services.looks import catalogue, resolve, shortlist, select_look
from app.services.storage import ensure_project_dirs, atomic_write_bytes
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import Clip, Candidate, Job, JobStatus, Project
from app.db.session import async_session_factory
from app.services.jobs import job_manager

router = APIRouter()
settings = get_settings()


@router.get("/looks")
async def list_looks():
    return catalogue()


class PreviewWord(BaseModel):
    start: float
    end: float
    word: str = Field(max_length=512)


class LookPreview(BaseModel):
    words: List[PreviewWord] = Field(max_length=600)
    duration: float = Field(gt=0)
    emphasis: str = Field("",max_length=1000)
    accent_word: str = Field("",max_length=16)


@router.post("/looks/preview")
async def preview_plan(payload: LookPreview):
    from app.services.editorial import timed_phrases
    from app.services.depth import accents
    words = [(max(0,w.start),w.end,w.word.strip()) for w in payload.words if w.word.strip()]
    cues = accents([{"words":[w.model_dump() for w in payload.words]}],0,payload.duration,
                   payload.emphasis,payload.accent_word)
    return dict(groups=list(timed_phrases(words,True)),cues=cues,
                recommended=select_look([]," ".join(w[2] for w in words),payload.duration))


async def studio_source(clip_id):
    async with async_session_factory() as session:
        clip = await session.get(Clip,clip_id)
        if not clip:
            raise HTTPException(404,"Unknown clip")
        project = await session.get(Project,clip.project_id)
        if not project or not project.source_path or not Path(project.source_path).is_file():
            raise HTTPException(409,"Source video unavailable")
        return clip,Path(project.source_path),ensure_project_dirs(clip.project_id)


@router.get("/clips/{clip_id}/studio")
async def open_studio(clip_id:str, raw:bool=False, layers:bool=False):
    clip,source,dirs = await studio_source(clip_id)
    timeline=bool((clip.settings or {}).get("studio"))
    generated=None if raw or timeline else await asyncio.to_thread(studio.generated_base,clip,dirs)
    if layers and generated:
        from app.services.layered import prepare
        try:
            generated=await asyncio.to_thread(prepare,clip,source,dirs,generated)
        except ValueError as error:
            raise HTTPException(422,str(error)) from error
    suffix=f".{generated.generated}" if generated else ""
    draft = dirs["metadata"]/f"{clip.id}{suffix}.timeline.json"
    original = generated or await asyncio.to_thread(studio.initial,clip,dirs["base"])
    edit = studio.Edit.model_validate_json(draft.read_bytes()) if draft.exists() else original
    fonts = []
    for file in (dirs["base"]/"fonts").glob("*.ttf"):
        fonts.append({"id":file.stem,"name":studio.font_info(file)})
    name,peaks = await asyncio.to_thread(studio.preview,clip,source,edit.generated)
    return dict(url=f"/api/data/projects/{clip.project_id}/previews/{name}",fonts=fonts,
                peaks=peaks,edit=edit,original=original,draft=draft.exists())


@router.put("/clips/{clip_id}/studio")
async def save_studio(clip_id:str, edit:studio.Edit):
    clip,_,dirs = await studio_source(clip_id)
    if any(s.b>clip.end_time-clip.start_time+.05 for s in edit.scenes):
        raise HTTPException(422,"Trim exceeds original clip")
    suffix=f".{edit.generated}" if edit.generated and not (clip.settings or {}).get("studio") else ""
    atomic_write_bytes(dirs["metadata"]/f"{clip.id}{suffix}.timeline.json",edit.model_dump_json().encode())
    return {"saved":True}


@router.post("/clips/{clip_id}/media")
async def import_media(clip_id:str,file:UploadFile):
    _,_,dirs=await studio_source(clip_id)
    name=Path(file.filename or "").name
    ext=Path(name).suffix.lower()
    if ext not in {".mp4",".webm",".jpg",".jpeg",".png",".wav",".m4a",".mp3"}:
        raise HTTPException(422,"Use MP4, WebM, PNG, JPEG, WAV, M4A or MP3")
    key=uuid.uuid4().hex+ext
    tmp=dirs["tmp"]/key
    try:
        with tmp.open("wb") as out:
            while chunk:=await file.read(1024*1024):
                if out.tell()+len(chunk)>512*1024**2:
                    raise HTTPException(413,"Maximum layer size is 512 MB")
                out.write(chunk)
        try:
            info=await asyncio.to_thread(studio.probe,tmp)
            streams=info["streams"]
            audio=any(s["codec_type"]=="audio" for s in streams)
            video=any(s["codec_type"]=="video" and not s.get("disposition",{}).get("attached_pic") for s in streams)
            fmt=info["format"]["format_name"].split(",")
            expected={".mp4":"mp4",".m4a":"mp4",".wav":"wav",".mp3":"mp3",".webm":"webm",
                      ".png":"png_pipe",".jpg":"jpeg_pipe",".jpeg":"jpeg_pipe"}[ext]
            if expected not in fmt or not (audio or video):
                raise ValueError()
            kind="image" if ext in (".png",".jpg",".jpeg") else "video" if video else "audio"
            length=3600 if kind=="image" else float(info["format"]["duration"])
            if not .1<=length<=86400:
                raise ValueError()
        except Exception:
            raise HTTPException(422,"Unreadable media or file type mismatch")
        folder=dirs["base"]/"media"
        folder.mkdir(exist_ok=True)
        tmp.replace(folder/key)
        return dict(file=key,name=name[:255],kind=kind,length=length,audio=audio)
    finally:
        tmp.unlink(missing_ok=True)


@router.post("/clips/{clip_id}/fonts")
async def upload_font(clip_id:str,file:UploadFile):
    _,_,dirs = await studio_source(clip_id)
    data = await file.read(12*1024*1024+1)
    if len(data)>12*1024*1024 or data[:4] not in (b"\x00\x01\x00\x00",b"OTTO"):
        raise HTTPException(422,"Choose a TTF or OTF font up to 12 MB")
    key = hashlib.sha256(data).hexdigest()[:32]
    tmp = dirs["tmp"]/f"{uuid.uuid4().hex}.font"
    tmp.write_bytes(data)
    try:
        name = await asyncio.to_thread(studio.font_info,tmp)
    except Exception:
        raise HTTPException(422,"This font could not be read")
    finally:
        tmp.unlink(missing_ok=True)
    folder = dirs["base"]/"fonts"
    folder.mkdir(exist_ok=True)
    atomic_write_bytes(folder/f"{key}.ttf",data)
    return {"id":key,"name":name}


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
    looks: str = ""
    graphic: str = "match"
    variants: bool = False
    layout: str = "center"
    typeface: str = "condensed"
    interpolation: str = "off"
    depth: str = "off"
    zoom: str = "off"
    finish: str = "speaker-cut"
    style: str = "auto"
    intro: bool = False
    captions: bool = True
    project_id: str
    candidate_ids: List[str]
    width: int = 1080
    height: int = 1920
    fps: int = 30


@router.post("/clips")
async def create_clip(payload: ClipCreate):
    edit = None
    if (payload.settings or {}).get("studio"):
        try:
            edit = studio.Edit.model_validate(payload.settings["studio"])
        except ValueError as exc:
            raise HTTPException(422,str(exc))
        if any(s.b>payload.end_time-payload.start_time+.05 for s in edit.scenes):
            raise HTTPException(422,"Scene exceeds source clip")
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
            duration=round(edit.duration if edit else payload.end_time - payload.start_time, 3),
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
    from sqlalchemy import text
    async with async_session_factory() as session:
        await session.execute(text("BEGIN IMMEDIATE"))
        project = await session.get(Project, payload.project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        created = []
        versions = shortlist(payload.looks) if payload.variants else []
        for cand_id, choice in ((cid,k) for cid in dict.fromkeys(payload.candidate_ids)
                                for k in (versions or [payload.looks])):
            existing = (await session.scalars(select(Clip.settings).where(Clip.candidate_id == cand_id,
                    Clip.project_id == payload.project_id, Clip.width == payload.width,
                    Clip.height == payload.height, Clip.status != "failed"))).all()
            cand = await session.get(Candidate, cand_id)
            if not cand or cand.project_id != payload.project_id:
                continue
            style = payload.style
            if style=="podcast":
                style="story"
            if style=="auto":
                style = "story" if cand.duration>=26 else "impact"
            look = {"caption_style":style,"reframe_mode":style} if style in ("impact","story") else {}
            look["emphasis"] = cand.topic or ""
            look.update(depth=payload.depth,zoom=payload.zoom)
            rate = "fast" if payload.finish=="smooth" and payload.interpolation=="off" else payload.interpolation
            look.update(layout=payload.layout,typeface=payload.typeface,interpolation=rate)
            if choice:
                look = resolve({**look,"looks":choice,"graphic":payload.graphic},
                               cand.transcript_excerpt or "",cand.duration,cand.explanation or "")
            if existing and (not choice or any((old or {}).get("looks")==look["looks"] for old in existing)):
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
                fps=60 if rate in ("fast","flow") else payload.fps,
                status="pending",
                settings={**look,"finish":payload.finish,"burn_captions": payload.captions, "intro": payload.intro},
            )
            session.add(clip)
            await session.flush()
            session.add(Job(id=uuid.uuid4().hex, type="RENDER_CLIP", project_id=payload.project_id,
                status=JobStatus.QUEUED, progress=0, total=100,
                result={"clip_id": clip.id, "project_id": payload.project_id}))
            created.append({"clip_id": clip.id, "candidate_id": cand_id, "start": clip.start_time, "end": clip.end_time})
        await session.commit()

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


@router.api_route("/data/projects/{project_id}/clips/{filename}",methods=["GET","HEAD"])
async def named_asset(project_id:str,filename:str):
    from fastapi.responses import FileResponse
    key,_,ext=filename.rpartition(".")
    if ext not in ("mp4","srt"):
        raise HTTPException(404)
    async with async_session_factory() as session:
        clip=await session.get(Clip,key)
        if not clip or clip.project_id!=project_id or not clip.output_path:
            raise HTTPException(404)
        path=Path(clip.output_path).with_suffix("."+ext)
        download_name=path.name
        if not path.is_file() and ext=="mp4":
            path=Path(settings.DATA_DIR)/"projects"/clip.project_id/"clips"/filename
        if not path.is_file():
            raise HTTPException(404)
        return FileResponse(path,filename=download_name,content_disposition_type="inline",
                            media_type="video/mp4" if ext=="mp4" else "application/x-subrip")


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
        if not 0 <= payload.get("start_time",clip.start_time) < payload.get("end_time",clip.end_time):
            raise HTTPException(400, "End time must be after start time")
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
        from sqlalchemy import text
        await session.execute(text("BEGIN IMMEDIATE"))
        clip = await session.get(Clip, clip_id)
        if not clip:
            raise HTTPException(status_code=404, detail="Clip not found")
        project_id = clip.project_id
        if clip.status in ("pending","queued","rendering"):
            raise HTTPException(409, "This clip already has a render in progress")
        clip.status = "queued"
        clip.error = None
        job_id = uuid.uuid4().hex
        session.add(Job(id=job_id,type="RENDER_CLIP",project_id=project_id,
                        status=JobStatus.QUEUED,progress=0,total=100,
                        result={"clip_id":clip.id,"project_id":project_id}))
        await session.commit()
    return {"clip_id": clip_id, "job_id": job_id, "status": "QUEUED"}


@router.get("/projects/{project_id}/downloads")
async def download_all(project_id: str):
    import asyncio
    import tempfile
    import zipfile
    from pathlib import Path
    from fastapi.responses import FileResponse
    from starlette.background import BackgroundTask

    async with async_session_factory() as session:
        paths = list(await session.scalars(select(Clip.output_path).where(
            Clip.project_id == project_id, Clip.status == "rendered")))
    if not paths:
        raise HTTPException(404, "No completed clips yet")

    def archive():
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
            name = Path(tmp.name)
        try:
            with zipfile.ZipFile(name, "w") as z:
                for path in paths:
                    z.write(path, Path(path).name)
            return name
        except Exception:
            name.unlink(missing_ok=True)
            raise
    name = await asyncio.to_thread(archive)
    return FileResponse(name, filename=Path(paths[0]).parent.name+".zip", background=BackgroundTask(name.unlink))


class Narration(BaseModel):
    text: str
    online: bool = False
    voice: str = ""
    rate: int = 0
    pitch: int = 0
    volume: int = 100


@router.post("/clips/{clip_id}/narration")
async def create_narration(clip_id: str, request: Narration):
    import asyncio
    import subprocess
    import sys
    from pathlib import Path
    from app.services.storage import ensure_project_dirs

    clip = await get_clip(clip_id)
    if not request.text.strip() or not -50 <= request.rate <= 50 or not 0 <= request.volume <= 100:
        raise HTTPException(400, "Enter narration and check rate and volume")
    token = uuid.uuid4().hex + (".mp3" if request.online else ".wav")
    dest = ensure_project_dirs(clip.project_id)["audio"] / token
    args = [sys.executable, str(Path(__file__).resolve().parents[3]/"narrate.py"),
            "--output", str(dest), "--rate", str(request.rate), "--volume", str(request.volume),
            "--pitch", str(request.pitch), "--voice="+request.voice]
    if request.online:
        args.append("--online")
    try:
        result = await asyncio.to_thread(subprocess.run, args+["--",request.text],
                                         capture_output=True, timeout=90)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Speech timed out. Try a shorter script or local speech.")
    if result.returncode or not dest.exists():
        raise HTTPException(422, "Speech generation failed. Check the voice, or try Windows speech.")
    return {"file": token}
