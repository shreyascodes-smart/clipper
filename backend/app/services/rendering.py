"""Clip rendering: FFmpeg encode, vertical reframing, caption burn-in, quality control."""
import math
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.services.storage import ensure_project_dirs

setup_logging()
import logging
logger = logging.getLogger("clippers.rendering")

settings = get_settings()


@dataclass
class RenderResult:
    ok: bool
    output_path: Optional[str] = None
    probe: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


def probe(path: Path) -> Dict[str, Any]:
    cmd = [
        settings.FFPROBE_BIN, "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        return {"error": res.stderr.strip()}
    import json
    return json.loads(res.stdout)


def choose_encoder() -> Tuple[str, List[str]]:
    """Prefer NVENC (NVIDIA), then AMF (AMD), then software libx264."""
    res = subprocess.run(
        [settings.FFMPEG_BIN, "-hide_banner", "-encoders"],
        capture_output=True, text=True,
    )
    encoders = res.stdout
    if "h264_nvenc" in encoders:
        return "h264_nvenc", ["-preset", "p4", "-tune", "hq", "-rc", "vbr", "-cq", "23"]
    if "h264_amf" in encoders:
        return "h264_amf", ["-preset", "balanced", "-qp", "23"]
    return "libx264", ["-preset", settings.DEFAULT_PRESET, "-crf", str(settings.DEFAULT_CRF)]


def face_positions(video_path: Path, start: float, end: float, sample_every: float = 0.5) -> List[Tuple[float, float, float]]:
    """Detect faces at sampled timestamps. Returns [(t, cx, cy)] normalized 0-1."""
    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    face_cascade = cv2.CascadeClassifier(cascade_path)
    if face_cascade.empty():
        return []
    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    positions: List[Tuple[float, float, float]] = []
    t = start
    while t <= end:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(gray, 1.1, 4, minSize=(60, 60))
        if len(faces):
            x, y, w, h = max(faces, key=lambda r: r[2] * r[3])
            fh, fw = frame.shape[:2]
            positions.append((t, (x + w / 2) / fw, (y + h / 3) / fh))
        t += sample_every
    cap.release()
    return positions


def smooth_path(positions: List[Tuple[float, float, float]]) -> List[Tuple[float, float, float]]:
    if not positions:
        return positions
    out = [positions[0]]
    for i in range(1, len(positions)):
        t0, x0, y0 = out[-1]
        t1, x1, y1 = positions[i]
        # exponential smoothing toward new sample
        alpha = 0.4
        out.append((t1, x0 + alpha * (x1 - x0), y0 + alpha * (y1 - y0)))
    return out


def crop_filter_for_reframing(
    source_w: int,
    source_h: int,
    target_w: int,
    target_h: int,
    mode: str,
    positions: Optional[List[Tuple[float, float, float]]] = None,
    crop_x: Optional[float] = None,
    crop_y: Optional[float] = None,
) -> str:
    """Build ffmpeg crop+scale filter string for vertical 9:16 output."""
    target_ratio = target_w / target_h
    source_ratio = source_w / source_h

    if source_ratio > target_ratio:
        crop_w = int(source_h * target_ratio)
        crop_h = source_h
    else:
        crop_w = source_w
        crop_h = int(source_w / target_ratio)

    crop_w = max(crop_w, 1)
    crop_h = max(crop_h, 1)

    cx, cy = 0.5, 0.5
    if mode == "face" and positions:
        xs = [p[1] for p in positions]
        ys = [p[2] for p in positions]
        xs.sort(); ys.sort()
        cx = xs[len(xs) // 2]
        cy = ys[len(ys) // 2]
    elif crop_x is not None and crop_y is not None:
        cx, cy = crop_x, crop_y

    x = max(0, min(1, cx)) * (source_w - crop_w)
    y = max(0, min(1, cy)) * (source_h - crop_h)
    x = int(round(x))
    y = int(round(y))

def caption_ass_path(segments: List[Dict[str, Any]], out_path: Path) -> Path:
    """Generate an ASS subtitle file from word-level segments (karaoke highlighting)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "[Script Info]\n"
        "Title: Clippers Captions\n"
        "ScriptType: v4.00+\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,Inter,44,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,4,2,2,30,30,40,1\n"
        "Style: Highlight,Inter,44,&H00FFFFFF,&H000000FF,&H0000FF00,&H80000000,1,0,0,0,100,100,0,0,1,4,2,2,2,30,30,40,1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = [header]

    def fmt(t: float) -> str:
        h = int(t // 3600)
        m = int((t % 3600) // 60)
        s = int(t % 60)
        cs = int(round((t - int(t)) * 100))
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

    for seg in segments:
        words = seg.get("words", [])
        if not words:
            continue
        start = fmt(seg["start"])
        end = fmt(seg["end"])
        body = ""
        for w in words:
            ws = fmt(w["start"])
            we = fmt(w["end"])
            dur_cs = max(1, int(round((w["end"] - w["start"]) * 100)))
            word = w["word"].replace("{", "").replace("}", "").replace("\\", "")
            body += f"{{\\k{dur_cs}}}{word} "
        lines.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{body.strip()}\n")

    with out_path.open("w", encoding="utf-8") as f:
        f.write("".join(lines))
    return out_path


def render_clip(
    project_id: str,
    clip_id: str,
    source_path: Path,
    start: float,
    end: float,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    reframe_mode: str = "auto",
    caption_segments: Optional[List[Dict[str, Any]]] = None,
    caption_style: str = "clean-minimal",
    crop_x: Optional[float] = None,
    crop_y: Optional[float] = None,
    progress_cb: Optional[callable] = None,
) -> RenderResult:
    """Render one vertical clip with reframing via FFmpeg."""
    dirs = ensure_project_dirs(project_id)
    out_path = dirs["clips"] / f"{clip_id}.mp4"
    tmp_path = dirs["tmp"] / f"{clip_id}.mp4.tmp"

    try:
        info = probe(source_path)
        streams = info.get("streams", [])
        video = next((s for s in streams if s.get("codec_type") == "video"), {})
        src_w = int(video.get("width", 0) or 0)
        src_h = int(video.get("height", 0) or 0)
        if not src_w or not src_h:
            return RenderResult(ok=False, error="source video has no video stream")

        mode = "face" if reframe_mode in ("auto", "face") else reframe_mode
        positions: Optional[List[Tuple[float, float, float]]] = None
        if mode == "face":
            raw = face_positions(source_path, start, end)
            positions = smooth_path(raw) if raw else None

        vf = crop_filter_for_reframing(src_w, src_h, width, height, mode, positions, crop_x, crop_y)

        encoder, enc_opts = choose_encoder()

        dur = max(0.1, end - start)
        cmd = [
            settings.FFMPEG_BIN, "-y", "-v", "error",
            "-ss", str(start),
            "-i", str(source_path),
            "-t", str(dur),
            "-vf", vf,
            "-c:v", encoder,
        ] + enc_opts + [
            "-c:a", "aac", "-b:a", settings.DEFAULT_AUDIO_BITRATE,
            "-r", str(fps),
            "-movflags", "+faststart",
            "-af", f"afade=t=in:st=0:d=0.3,afade=t=out:st={max(0.1, dur - 0.3)}:d=0.3",
            str(tmp_path),
        ]

        logger.info("render.start", extra={"clip_id": clip_id, "encoder": encoder})
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            return RenderResult(ok=False, error=res.stderr.strip()[-1500:])

        os.replace(tmp_path, out_path)
        probe_info = probe(out_path)
        ok = _verify(probe_info, width, height, dur)
        if not ok:
            return RenderResult(ok=False, output_path=str(out_path), probe=probe_info, error="quality check failed")
        return RenderResult(ok=True, output_path=str(out_path), probe=probe_info)
    except Exception as exc:  # noqa
        logger.exception("render.failed", extra={"clip_id": clip_id})
        return RenderResult(ok=False, error=str(exc))


def _verify(probe_info: Dict[str, Any], width: int, height: int, expected_dur: float) -> bool:
    streams = probe_info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    if int(video.get("width", 0) or 0) != width or int(video.get("height", 0) or 0) != height:
        return False
    if not audio:
        return False
    try:
        dur = float(probe_info.get("format", {}).get("duration", 0) or 0)
        if abs(dur - expected_dur) > 2.0:
            return False
    except Exception:
        return False
    return True

    return f"crop={crop_w}:{crop_h}:{x}:{y},scale={target_w}:{target_h}:flags=lanczos"
