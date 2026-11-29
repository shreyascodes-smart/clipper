"""Project filesystem layout, atomic writes, and manifest management."""
import json
import os
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from app.core.config import get_settings


settings = get_settings()
DATA_ROOT = Path(settings.DATA_DIR)


def project_dir(project_id: str) -> Path:
    return DATA_ROOT / "projects" / project_id


def ensure_project_dirs(project_id: str) -> Dict[str, Path]:
    base = project_dir(project_id)
    dirs = {
        "base": base,
        "source": base / "source",
        "audio": base / "audio",
        "transcripts": base / "transcripts",
        "candidates": base / "candidates",
        "thumbnails": base / "thumbnails",
        "previews": base / "previews",
        "clips": base / "clips",
        "hyperframes": base / "hyperframes",
        "metadata": base / "metadata",
        "renders": base / "renders",
        "tmp": base / "tmp",
    }
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    return dirs


def manifest_path(project_id: str) -> Path:
    return project_dir(project_id) / "manifest.json"


def load_manifest(project_id: str) -> Dict[str, Any]:
    p = manifest_path(project_id)
    if not p.exists():
        return {}
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_manifest(project_id: str, manifest: Dict[str, Any]) -> None:
    base = project_dir(project_id)
    base.mkdir(parents=True, exist_ok=True)
    tmp = base / "manifest.json.tmp"
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    os.replace(tmp, manifest_path(project_id))


def unique_id() -> str:
    return uuid.uuid4().hex


def safe_filename(name: str) -> str:
    keep = "-_.() "
    return "".join(c for c in name if c.isalnum() or c in keep).strip() or "untitled"


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def cleanup_tmp(project_id: str, keep: Optional[list] = None) -> None:
    """Remove temp files for a project, never touching final renders."""
    keep = keep or []
    tmp = project_dir(project_id) / "tmp"
    if not tmp.exists():
        return
    for item in tmp.iterdir():
        if item.name in keep:
            continue
        if item.is_dir():
            shutil.rmtree(item, ignore_errors=True)
        else:
            item.unlink(missing_ok=True)
