"""System status: real hardware, storage, queue, and provider info for the dashboard."""
import shutil
import subprocess
from typing import Any, Dict, List

from fastapi import APIRouter

from app.core.config import get_settings
from app.db.session import async_session_factory
from app.schemas.job import JobOut

router = APIRouter()
settings = get_settings()


def _gpu_info() -> List[Dict[str, Any]]:
    gpus: List[Dict[str, Any]] = []
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.used,utilization.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5,
        )
        if res.returncode == 0:
            for line in res.stdout.strip().splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 4:
                    gpus.append({
                        "name": parts[0],
                        "vram_total_mb": int(float(parts[1])),
                        "vram_used_mb": int(float(parts[2])),
                        "utilization_pct": int(float(parts[3])),
                    })
    except Exception:
        pass
    return gpus


@router.get("/system/status")
async def system_status() -> Dict[str, Any]:
    import psutil, os, asyncio
    from pathlib import Path
    from sqlalchemy import select, func
    from app.db.models import Job, Project, Clip

    cpu = psutil.cpu_count()
    cpu_pct = await asyncio.to_thread(psutil.cpu_percent, interval=0.2)
    vm = psutil.virtual_memory()
    ram_total_gb = round(vm.total / (1024 ** 3), 1)
    ram_used_gb = round(vm.used / (1024 ** 3), 1)
    ram_pct = vm.percent

    disk = shutil.disk_usage(settings.DATA_DIR)
    data_dir = Path(settings.DATA_DIR)
    # measure project data footprint
    footprint = 0
    if data_dir.exists():
        for root, _dirs, files in os.walk(data_dir):
            for f in files:
                try:
                    footprint += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass

    async with async_session_factory() as session:
        active = (await session.execute(
            select(func.count(Job.id)).where(
                Job.status.in_(["QUEUED", "DOWNLOADING", "PREPROCESSING", "TRANSCRIBING",
                                "ANALYZING", "RANKING", "GENERATING", "RENDERING", "QUALITY_CHECK"])
            )
        )).scalar() or 0
        projects = (await session.execute(select(func.count(Project.id)))).scalar() or 0
        clips = (await session.execute(select(func.count(Clip.id)))).scalar() or 0
        rendered = (await session.execute(select(func.count(Clip.id)).where(Clip.status == "rendered"))).scalar() or 0
        recent_jobs = (await session.execute(
            select(Job).order_by(Job.created_at.desc()).limit(6)
        )).scalars().all()

    encoders = ""
    try:
        res = subprocess.run([settings.FFMPEG_BIN, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=5)
        encoders = res.stdout
    except Exception:
        pass
    hw_encoder = "h264_nvenc" if "h264_nvenc" in encoders else ("h264_amf" if "h264_amf" in encoders else "libx264")

    return {
        "cpu": {"cores": cpu, "used_pct": cpu_pct},
        "ram": {"total_gb": ram_total_gb, "used_gb": ram_used_gb, "used_pct": ram_pct},
        "gpu": await asyncio.to_thread(_gpu_info),
        "encoder": hw_encoder,
        "storage": {
            "data_dir": str(data_dir),
            "disk_total_gb": round(disk.total / (1024 ** 3), 1),
            "disk_free_gb": round(disk.free / (1024 ** 3), 1),
            "projects_footprint_mb": round(footprint / (1024 ** 2), 1),
        },
        "queue": {"active_jobs": active},
        "counts": {"projects": projects, "clips": clips, "rendered_clips": rendered},
        "recent_jobs": [JobOut.model_validate(j) for j in recent_jobs],
        "cloud_ai_enabled": settings.CLOUD_AI_ENABLED,
        "whisper": {"model": settings.WHISPER_MODEL, "device": settings.WHISPER_DEVICE},
    }