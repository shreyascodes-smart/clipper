"""Source ingestion: YouTube (yt-dlp) and direct file upload. Modular and rights-aware."""
import asyncio
import json
import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlparse, parse_qs, urlunparse

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.services.storage import atomic_write_bytes, ensure_project_dirs, safe_filename, unique_id

setup_logging()
import logging
logger = logging.getLogger("clippers.ingestion")

settings = get_settings()


class IngestionError(Exception):
    pass


import re
from urllib.parse import urlparse, parse_qs, urlunparse

def is_youtube_url(url: str) -> bool:
    parsed = urlparse(url)
    return (parsed.scheme in ("https","http") and parsed.hostname in
            ("youtube.com","www.youtube.com","m.youtube.com","youtu.be")
            and bool(extract_youtube_id(url)))


def extract_youtube_id(url: str) -> Optional[str]:
    """Extract the YouTube video ID from a (possibly mangled/duplicated/padded) URL string.

    Handles youtu.be/<id>, youtube.com/watch?v=<id>, /shorts/<id>, /embed/<id>, /live/<id>.
    Returns the 11-char video ID or None.
    """
    if not url:
        return None
    # youtu.be/<id>
    m = re.search(r"youtu\.be/([A-Za-z0-9_-]{11})", url)
    if m:
        return m.group(1)
    # youtube.com/watch?v=<id>
    m = re.search(r"[?&]v=([A-Za-z0-9_-]{11})", url)
    if m:
        return m.group(1)
    # youtube.com/shorts/<id>, /embed/<id>, /live/<id>
    m = re.search(r"youtube\.com/(?:shorts|embed|live)/([A-Za-z0-9_-]{11})", url)
    if m:
        return m.group(1)
    return None


def sanitize_youtube_url(url: str) -> str:
    """Return a clean, canonical youtube.com/watch?v=<id> URL from any messy input.

    Strips duplicated/padded copies of the URL, tracking params, si= tokens, etc.
    If extraction fails, returns the original trimmed input.
    """
    if not url:
        return url
    vid = extract_youtube_id(url)
    if vid:
        return f"https://www.youtube.com/watch?v={vid}"
    return url.strip()


def probe(path: Path) -> Dict[str, Any]:
    """FFprobe stream/format metadata. Returns dict with video/audio streams and format."""
    cmd = [
        settings.FFPROBE_BIN,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise IngestionError(f"ffprobe failed: {res.stderr.strip()}")
    import json
    data = json.loads(res.stdout)
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
    fmt = data.get("format", {})
    duration = float(fmt.get("duration", 0) or video.get("duration", 0) or 0)
    return {
        "duration": duration,
        "width": int(video.get("width", 0) or 0),
        "height": int(video.get("height", 0) or 0),
        "fps": _eval_fps(video.get("r_frame_rate")),
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name"),
        "format_name": fmt.get("format_name"),
        "size_bytes": int(fmt.get("size", 0) or 0),
    }


def _eval_fps(rate: str) -> float:
    try:
        if "/" in str(rate):
            num, den = str(rate).split("/")
            return float(num) / float(den)
        return float(rate)
    except Exception:
        return 0.0


def download_youtube(url: str, dest_dir: Path, report=None, resolution=1080) -> Dict[str, Any]:
    # Keep partial streams through retries, then discard this job's scratch area.
    import tempfile
    dest_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest_dir) as work:
        return _download_youtube(url, dest_dir, report, resolution, work)


def _download_youtube(url, dest_dir, report, resolution, work):
    """Download via yt-dlp with exponential-backoff retries and optimized settings."""
    import json
    import time

    dest_dir.mkdir(parents=True, exist_ok=True)
    out_tmpl = "%(id)s.%(ext)s"
    
    height = str(resolution) if resolution in (720,1080,1440) else "1080"
    cmd = [
        __import__("sys").executable, "-m", "yt_dlp",
        "--no-playlist", "--js-runtimes", "node",
        "-f", settings.YTDLP_FORMAT.replace("{height}", height),
        "--merge-output-format", "mp4",
        # Speed optimizations
        "--concurrent-fragments", "8",
        "--buffer-size", "256K",
        "--socket-timeout", "20",
        # Throttle settings for reliability
        "--throttled-rate", "100K",  # Minimum rate before considering throttled
        # Progress and error handling
        "--no-warnings",
        "--progress", "--progress-delta", "1",
        "--progress-template", "download:CLIP %(progress._percent_str)s|%(progress._eta_str)s|%(progress.speed)s",
        "--newline",  # Progress on new lines for better parsing
        "-P", str(dest_dir.resolve()), "-P", "temp:"+str(Path(work).resolve()),
        "-o", out_tmpl,
        url,
    ]

    last_error = ""
    download_start = time.time()
    
    for attempt in range(1, settings.YTDLP_MAX_RETRIES + 1):
        logger.info("ytdlp.attempt", extra={"attempt": attempt, "url": url[:60]})
        from collections import deque
        tail = deque(maxlen=6)
        with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              text=True,errors="replace") as child:
            try:
                for line in child.stdout:
                    if line.startswith("CLIP ") and report:
                        percent, eta, speed = line[5:].strip().split("|", 2)
                        try:
                            rate = f" · {float(speed) * 8 / 1e6:.1f} Mbps"
                        except ValueError:
                            rate = ""
                        report(f"Downloading stream {percent.strip()}{rate} · ETA {eta.strip()}")
                    elif not line.startswith("CLIP "):
                        tail.append(line.strip())
            except BaseException:
                child.terminate()
                raise
        if child.returncode == 0:
            download_duration = time.time() - download_start
            logger.info("ytdlp.success", extra={
                "attempt": attempt,
                "duration": round(download_duration, 2),
                "url": url[:60]
            })
            break
        
        last_error = " ".join(tail)[-900:]
        if attempt < settings.YTDLP_MAX_RETRIES:
            delay = settings.YTDLP_RETRY_BASE_DELAY * (2 ** (attempt - 1))
            logger.warning("yt-dlp.retry", extra={
                "attempt": attempt, 
                "delay": delay, 
                "error": last_error[:200]
            })
            time.sleep(delay)
    else:
        raise IngestionError(f"yt-dlp failed after {settings.YTDLP_MAX_RETRIES} attempts: {last_error}")

    files = [f for f in dest_dir.iterdir() if f.suffix.lower() in {".mp4",".mkv",".webm",".mov"}]
    video_files = [f for f in files if f.is_file() and not f.name.endswith((".tmp", ".part"))]
    if not video_files:
        all_files = [f.name for f in files if f.is_file()]
        raise IngestionError(
            f"yt-dlp reported success but no video file found. "
            f"Files in output dir: {all_files}"
        )
    video_file = max(video_files, key=lambda p: p.stat().st_mtime)
    
    # Get metadata from ffprobe
    logger.info("ytdlp.probing", extra={"file": video_file.name})
    info = probe(video_file)
    
    return {
        "source_path": str(video_file),
        "source_url": url,
        "source_name": video_file.name,
        "duration": info["duration"],
        "width": info["width"],
        "height": info["height"],
        "fps": info["fps"],
        "video_codec": info["video_codec"],
        "audio_codec": info["audio_codec"],
        "format_name": info["format_name"],
        "size_bytes": info["size_bytes"],
        "ingested_at": datetime.utcnow().isoformat(),
        "meta": {},
    }


def save_upload(file_bytes: bytes, filename: str, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    safe = safe_filename(filename)
    dest = dest_dir / f"{unique_id()}_{safe}"
    atomic_write_bytes(dest, file_bytes)
    return dest


def ingest_source(project_id: str, source_url: Optional[str], file_bytes: Optional[bytes], filename: Optional[str]) -> Dict[str, Any]:
    dirs = ensure_project_dirs(project_id)
    source_dir = dirs["source"]

    if source_url:
        if not settings.YTDLP_ENABLED:
            raise IngestionError("YouTube ingestion is disabled in settings")
        source_url = sanitize_youtube_url(source_url)
        if not is_youtube_url(source_url):
            raise IngestionError("Only YouTube URLs are supported for URL ingestion")
        info = download_youtube(source_url, source_dir)
    elif file_bytes and filename:
        source_path = save_upload(file_bytes, filename, source_dir)
        info = probe(source_path)
        info = {
            "source_path": str(source_path),
            "source_url": source_url,
            "source_name": source_path.name,
            "duration": info["duration"],
            "width": info["width"],
            "height": info["height"],
            "fps": info["fps"],
            "video_codec": info["video_codec"],
            "audio_codec": info["audio_codec"],
            "format_name": info["format_name"],
            "size_bytes": info["size_bytes"],
            "ingested_at": datetime.utcnow().isoformat(),
            "meta": {},
        }
    else:
        raise IngestionError("No source provided: expected a YouTube URL or an uploaded file")
    return info


async def download_youtube_async(url: str, dest_dir: Path) -> Dict[str, Any]:
    """Async version of download_youtube that runs in a thread executor to avoid blocking the event loop."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, download_youtube, url, dest_dir)


async def ingest_source_async_result(project_id: str, source_url: str) -> Dict[str, Any]:
    """YouTube-only async ingestion that returns the info dict directly (no file-upload branch)."""
    dirs = ensure_project_dirs(project_id)
    source_dir = dirs["source"]
    if not settings.YTDLP_ENABLED:
        raise IngestionError("YouTube ingestion is disabled in settings")
    return await download_youtube_async(source_url, source_dir)


async def ingest_source_async(project_id: str, source_url: Optional[str], file_bytes: Optional[bytes], filename: Optional[str]) -> Dict[str, Any]:
    """Async version of ingest_source for YouTube URLs (runs download in thread executor)."""
    dirs = ensure_project_dirs(project_id)
    source_dir = dirs["source"]

    if source_url:
        if not settings.YTDLP_ENABLED:
            raise IngestionError("YouTube ingestion is disabled in settings")
        if not is_youtube_url(source_url):
            raise IngestionError("Only YouTube URLs are supported for URL ingestion")
        info = await download_youtube_async(source_url, source_dir)
