"""User-facing export library, separate from internal source and render caches."""
import os
import re
import shutil
import threading
import unicodedata
from itertools import count
from pathlib import Path

from .storage import DATA_ROOT, project_dir, atomic_write_bytes

ROOT = DATA_ROOT / "exports"
_lock = threading.Lock()


def clean(value, limit=48):
    text = unicodedata.normalize("NFC",value or "")
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]'," ",text)
    text = " ".join(text.split()).strip(" .-")
    text = text.encode("utf-16-le")[:limit*2].decode("utf-16-le","ignore").rstrip(" .-")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?",text):
        text = "_"+text
    return text


def numbered(base):
    yield base
    for n in count(2):
        yield f"{base} ({n})"


def folder(project_id,name):
    pointer = project_dir(project_id)/"metadata"/"export-folder.txt"
    with _lock:
        ROOT.mkdir(parents=True,exist_ok=True)
        if pointer.exists():
            key = pointer.read_text(encoding="utf8")
            if key and clean(key,80)==key and not (ROOT/key).is_symlink():
                (ROOT/key).mkdir(exist_ok=True)
                return ROOT/key
            raise ValueError("Invalid export folder")
        taken = {p.name.casefold() for p in ROOT.iterdir()}
        for key in numbered(clean(name,40) or "Untitled project"):
            if key.casefold() in taken:
                continue
            try:
                (ROOT/key).mkdir()
            except FileExistsError:
                continue
            pointer.parent.mkdir(parents=True,exist_ok=True)
            atomic_write_bytes(pointer,key.encode("utf8"))
            return ROOT/key


def link(source,dest):
    # Renderers replace their cache files atomically, so older links stay intact.
    try:
        os.link(source,dest)
    except FileExistsError:
        raise
    except OSError:
        with source.open("rb") as reader, dest.open("xb") as writer:
            try:
                shutil.copyfileobj(reader,writer)
            except Exception:
                writer.close()
                dest.unlink(missing_ok=True)
                raise


def publish(directory,clip,candidate,source,has_subtitles=True):
    opts = clip.settings or {}
    timeline = opts.get("studio") or {}
    title = next((l.get("text") for l in timeline.get("layers",[]) if l.get("kind")=="title"
                  and l.get("text") and l["text"]!="New title"),None)
    line = title or opts.get("emphasis") or (candidate and (candidate.topic or candidate.title))
    if not line:
        line = " ".join(l["text"] for l in timeline.get("layers",[])[:2])
    style = "Timeline" if timeline else opts.get("look_name") or opts.get("finish") or "Clip"
    minutes,seconds = divmod(int(clip.start_time),60)
    stamp = f"{minutes//60:02d}-{minutes%60:02d}-{seconds:02d}"
    headline=clean(line,50)
    if len(clean(line,64))>len(headline) and " " in headline:
        headline=headline.rsplit(" ",1)[0]
    base = " - ".join([directory.name,headline or "Highlight",stamp,
                      clean(style,20) or "Clip",f"{min(clip.width,clip.height)}p"])
    subtitle = source.with_suffix(".srt")
    with _lock:
        for name in numbered(base):
            dest = directory/(name+".mp4")
            sidecar = directory/(name+".srt")
            if dest.exists() and dest.samefile(source):
                return dest
            if sidecar.exists():
                continue
            try:
                link(source,dest)
            except FileExistsError:
                continue
            try:
                if has_subtitles and subtitle.is_file():
                    link(subtitle,sidecar)
            except Exception:
                dest.unlink(missing_ok=True)
                raise
            return dest


async def organize_existing():
    import asyncio
    import logging
    from sqlalchemy import select
    from app.db.models import Candidate,Clip,Project
    from app.db.session import async_session_factory
    async with async_session_factory() as session:
        rows = await session.execute(select(Clip,Project.name,Candidate).join(
            Project,Project.id==Clip.project_id).outerjoin(Candidate,Candidate.id==Clip.candidate_id)
            .where(Clip.status=="rendered").order_by(Clip.created_at,Clip.id))
        for clip,name,candidate in rows:
            source=Path(clip.output_path or "")
            if source.parent!=project_dir(clip.project_id)/"clips" or not source.is_file():
                continue
            try:
                directory=folder(clip.project_id,name)
                clip.output_path=str(await asyncio.to_thread(publish,directory,clip,candidate,source))
            except OSError:
                logging.exception("Unable to organize export %s",clip.id)
        await session.commit()
