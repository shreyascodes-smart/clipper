"""Clip rendering: FFmpeg encode, dynamic vertical reframing, caption burn-in, QC."""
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


def choose_encoder() -> Tuple[str, List[str], bool]:
    """Prefer NVENC (NVIDIA), then AMF (AMD), then software libx264.
    
    Returns: (encoder_name, encoder_options, use_gpu_filters)
    """
    try:
        res = subprocess.run(
            [settings.FFMPEG_BIN, "-hide_banner", "-encoders"],
            capture_output=True, text=True, timeout=5
        )
        encoders = res.stdout
    except Exception as exc:
        logger.warning("encoder_detection_failed", extra={"error": str(exc)})
        encoders = ""
    
    # Check for GPU filters support
    use_gpu_filters = False
    try:
        res_filters = subprocess.run(
            [settings.FFMPEG_BIN, "-hide_banner", "-filters"],
            capture_output=True, text=True, timeout=5
        )
        use_gpu_filters = "scale_cuda" in res_filters.stdout
    except Exception:
        pass
    
    if "h264_nvenc" in encoders:
        logger.info("encoder.selected", extra={"encoder": "h264_nvenc", "gpu_filters": use_gpu_filters})
        return "h264_nvenc", ["-preset", "p4", "-tune", "hq", "-rc", "vbr", "-cq", "23"], use_gpu_filters
    if "h264_amf" in encoders:
        logger.info("encoder.selected", extra={"encoder": "h264_amf"})
        return "h264_amf", ["-preset", "balanced", "-qp", "23"], False
    logger.info("encoder.selected", extra={"encoder": "libx264 (software)"})
    return "libx264", ["-preset", settings.DEFAULT_PRESET, "-crf", str(settings.DEFAULT_CRF)], False


# ---------------------------------------------------------------------------
# Reframing engine (Phase 6): face detect -> track -> velocity-limited smooth
# ---------------------------------------------------------------------------

def face_positions(video_path: Path, start: float, end: float, sample_every: float = 0.25) -> List[Tuple[float, float, float]]:
    """Detect faces at sampled timestamps. Returns [(t, cx, cy)] normalized 0-1."""
    try:
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        face_cascade = cv2.CascadeClassifier(cascade_path)
        if face_cascade.empty():
            return []
    except Exception:
        return []
    cap = cv2.VideoCapture(str(video_path))
    positions: List[Tuple[float, float, float]] = []
    t = start
    while t <= end:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(gray, 1.1, 4, minSize=(48, 48))
        if len(faces):
            x, y, w, h = max(faces, key=lambda r: r[2] * r[3])
            fh, fw = frame.shape[:2]
            positions.append((t, (x + w / 2) / fw, (y + h / 3) / fh))
        t += sample_every
    cap.release()
    return positions


def smooth_crop_path(positions: List[Tuple[float, float, float]]) -> List[Tuple[float, float, float]]:
    """Velocity-limited exponential smoothing to prevent sudden camera jumps."""
    if not positions:
        return positions
    out: List[Tuple[float, float, float]] = [positions[0]]
    max_step = 0.08  # max normalized movement per sample -> prevents jitter
    for i in range(1, len(positions)):
        t0, x0, y0 = out[-1]
        t1, x1, y1 = positions[i]
        dx = x1 - x0
        dy = y1 - y0
        # clamp step magnitude
        dist = math.hypot(dx, dy)
        if dist > max_step:
            dx = dx / dist * max_step
            dy = dy / dist * max_step
        out.append((t1, x0 + dx, y0 + dy))
def crop_filter_for_reframing(
    source_w: int,
    source_h: int,
    target_w: int,
    target_h: int,
    mode: str,
    positions: Optional[List[Tuple[float, float, float]]] = None,
    crop_x: Optional[float] = None,
    crop_y: Optional[float] = None,
    use_gpu: bool = False,
) -> str:
    """Static crop+scale filter string for vertical 9:16 output.
    
    Args:
        use_gpu: If True, use scale_cuda instead of scale (requires NVENC)
    """
    target_ratio = target_w / target_h
    source_ratio = source_w / source_h

    if source_ratio > target_ratio:
        crop_w = int(source_h * target_ratio)
        crop_h = source_h
    else:
        crop_w = source_w
        crop_h = int(source_w / target_ratio)

    crop_w = max(2, crop_w)
    crop_h = max(2, crop_h)
    # even dimensions for libx264/yuv420p
    crop_w -= crop_w % 2
    crop_h -= crop_h % 2

    cx, cy = 0.5, 0.5
    if mode in ("face", "auto") and positions:
        xs = [p[1] for p in positions]
        ys = [p[2] for p in positions]
        xs.sort(); ys.sort()
        cx = xs[len(xs) // 2]
        cy = ys[len(ys) // 2]
    elif crop_x is not None and crop_y is not None:
        cx, cy = crop_x, crop_y

    x = int(round(max(0.0, min(1.0, cx)) * (source_w - crop_w)))
    y = int(round(max(0.0, min(1.0, cy)) * (source_h - crop_h)))

    # Use GPU-accelerated scaling if available
    if use_gpu:
        return f"crop={crop_w}:{crop_h}:{x}:{y},scale_cuda={target_w}:{target_h}"
    else:
        return f"crop={crop_w}:{crop_h}:{x}:{y},scale={target_w}:{target_h}:flags=lanczos"


def _ffmpeg_expr(t: float) -> float:
    """clamp helper not used at runtime; kept for parity."""
    return max(0.0, min(1.0, t))


def dynamic_crop_filter(
    source_w: int,
    source_h: int,
    target_w: int,
    target_h: int,
    positions: List[Tuple[float, float, float]],
) -> Optional[str]:
    """Build a time-varying crop window that follows the face (dynamic reframing).

    Uses ffmpeg crop with lerp() over the smoothed face track. Falls back to None
    when there is insufficient tracking data.
    """
    if len(positions) < 2:
        return None
    target_ratio = target_w / target_h
    source_ratio = source_w / source_h
    if source_ratio > target_ratio:
        crop_w = int(source_h * target_ratio)
        crop_h = source_h
    else:
        crop_w = source_w
        crop_h = int(source_w / target_ratio)
    crop_w -= crop_w % 2
    crop_h -= crop_h % 2
    crop_w = max(2, crop_w)
    crop_h = max(2, crop_h)

    max_x = max(0, source_w - crop_w)
    max_y = max(0, source_h - crop_h)

    t0 = positions[0][0]
    # Build piecewise lerp expression: start from first, blend toward each next sample.
    x_expr = f"{positions[0][1] * max_x:.1f}"
    y_expr = f"{positions[0][2] * max_y:.1f}"
    for i in range(1, len(positions)):
        prev_t, prev_x, prev_y = positions[i - 1]
        cur_t, cur_x, cur_y = positions[i]
        # time within the clip (positions already relative to clip start in face_positions? no) -> use clip-relative
        span = max(0.001, cur_t - prev_t)
        # gradient (per second)
        gx = (cur_x - prev_x) * max_x / span
        gy = (cur_y - prev_y) * max_y / span
        # piecewise: if t < cur_t: interpolate from prev value using gradient
        x_expr = f"if(lt(t,{cur_t:.2f}),max(0,min({max_x},{prev_x * max_x:.1f}+{gx:.2f}*(t-{prev_t:.2f}))),{x_expr})"
        y_expr = f"if(lt(t,{cur_t:.2f}),max(0,min({max_y},{prev_y * max_y:.1f}+{gy:.2f}*(t-{prev_t:.2f}))),{y_expr})"

    return (
        f"crop={crop_w}:{crop_h}:'{x_expr}':'{y_expr}',"
        f"scale={target_w}:{target_h}:flags=lanczos"
    )
CAPTION_STYLES = {
    "clean-minimal":    dict(font="Inter", size=52, color="&H00FFFFFF", outline=3, shadow=1, bold=1, align=2, marginv=140),
    "minimal-white":    dict(font="Inter", size=48, color="&H00FFFFFF", outline=2, shadow=0, bold=0, align=2, marginv=110),
    "modern-podcast":   dict(font="Inter", size=50, color="&H00FFFFFF", outline=4, shadow=2, bold=1, align=2, marginv=160),
    "bold-creator":     dict(font="Arial", size=60, color="&H0000FFFF", outline=5, shadow=2, bold=1, align=2, marginv=150),
    "cinematic":        dict(font="Georgia", size=44, color="&H00FFFFFF", outline=0, shadow=2, bold=0, align=2, marginv=180),
    "editorial":        dict(font="Inter", size=46, color="&H00FFFFFF", outline=2, shadow=1, bold=0, align=2, marginv=150),
    "documentary":      dict(font="Georgia", size=44, color="&H00FFFFFF", outline=2, shadow=1, bold=0, align=2, marginv=140),
    "high-contrast":    dict(font="Arial", size=54, color="&H0000FFFF", outline=6, shadow=0, bold=1, align=2, marginv=150),
    "dynamic-word-pop": dict(font="Inter", size=54, color="&H0000FFFF", outline=4, shadow=2, bold=1, align=2, marginv=150),
    "premium-motion":   dict(font="Inter", size=48, color="&H00FFFFFF", outline=3, shadow=2, bold=1, align=2, marginv=160),
}


def _fmt_ass_time(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    cs = int(round((t - int(t)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def caption_ass_path(segments: List[Dict[str, Any]], out_path: Path, style: str = "clean-minimal", exclude_before: float = 0.0) -> Path:
    """Generate an ASS subtitle file with word-level karaoke highlighting.

    Timestamps are re-based to clip-relative time (t - exclude_before).
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    st = CAPTION_STYLES.get(style, CAPTION_STYLES["clean-minimal"])
    header = (
        "[Script Info]\n"
        "Title: Clippers Captions\n"
        "ScriptType: v4.00+\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n"
        "PlayResX: 1080\n"
        "PlayResY: 1920\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{st['font']},{st['size']},{st['color']},&H000000FF,&H00000000,&H80000000,"
        f"{st['bold']},0,0,0,100,100,0,0,1,{st['outline']},{st['shadow']},{st['align']},40,40,{st['marginv']},1\n"
        f"Style: Pop,{st['font']},{st['size'] + 6},&H0000D7FF,&H000000FF,&H00000000,&H80000000,"
        f"{st['bold']},0,0,0,100,100,0,0,1,{st['outline']},{st['shadow']},{st['align']},40,40,{st['marginv']},1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = [header]
    for seg in segments:
        words = seg.get("words") or []
        if not words:
            continue
        rel_start = max(0.0, seg["start"] - exclude_before)
        rel_end = max(rel_start + 0.1, seg["end"] - exclude_before)
        body = ""
        for w in words:
            w_start = max(0.0, w["start"] - exclude_before)
            w_end = max(w_start + 0.05, w["end"] - exclude_before)
            if w_end < 0:
                continue
            dur_cs = max(1, int(round((w_end - w_start) * 100)))
            word = str(w.get("word", "")).replace("{", "").replace("}", "").replace("\\", "")
            body += word + " " if len(words) == 1 else f"{{\\k{dur_cs}}}{word} "
        if not body.strip():
            continue
        lines.append(f"Dialogue: 0,{_fmt_ass_time(rel_start)},{_fmt_ass_time(rel_end)},Default,,0,0,0,,{body.strip()}\n")

    with out_path.open("w", encoding="utf-8") as f:
        f.write("".join(lines))
    return out_path
def _esc_subtitles_path(p: Path) -> str:
    s = str(p).replace("\\", "/")
    # escape filter-graph special chars for subtitles= filename
    s = s.replace(":", "\\:").replace("'", "\\'").replace(",", "\\,")
    return chr(39) + s + chr(39)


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
    burn_captions: bool = True,
    intro: bool = False,
    progress_cb: Optional[Any] = None,
) -> RenderResult:
    """Render one vertical clip: dynamic reframe + optional caption burn-in + QC."""
    import time
    render_start = time.time()
    
    dirs = ensure_project_dirs(project_id)
    out_path = dirs["clips"] / f"{clip_id}.mp4"
    tmp_path = dirs["tmp"] / f"{clip_id}_tmp.mp4"
    dur = max(0.1, end - start)

    def _cb(pct: int, msg: str) -> None:
        if progress_cb:
            try:
                progress_cb(pct, msg)
            except Exception:
                pass

    try:
        _cb(5, "Probing source")
        info = probe(source_path)
        streams = info.get("streams", [])
        video = next((s for s in streams if s.get("codec_type") == "video"), {})
        src_w = int(video.get("width", 0) or 0)
        src_h = int(video.get("height", 0) or 0)
        if not src_w or not src_h:
            return RenderResult(ok=False, error="source video has no video stream")

        _cb(15, "Analyzing framing")
        mode = "face" if reframe_mode in ("auto", "face", "dynamic") else reframe_mode
        
        # Detect encoder and GPU capabilities
        encoder, enc_opts, use_gpu_filters = choose_encoder()
        
        use_gpu_filters = False
        vf = ""
        if mode in ("face", "dynamic"):
            positions = smooth_crop_path(face_positions(source_path, start, end))
            if reframe_mode == "dynamic" and len(positions) >= 2:
                dyn = dynamic_crop_filter(src_w, src_h, width, height, positions)
                vf = dyn or crop_filter_for_reframing(src_w, src_h, width, height, mode, positions, crop_x, crop_y, use_gpu_filters)
            else:
                vf = crop_filter_for_reframing(src_w, src_h, width, height, mode, positions, crop_x, crop_y, use_gpu_filters)
        else:
            vf = crop_filter_for_reframing(src_w, src_h, width, height, mode, None, crop_x, crop_y, use_gpu_filters)

        if burn_captions and caption_segments:
            _cb(35, "Building captions")
            ass_path = dirs["tmp"] / f"{clip_id}.ass"
            caption_ass_path(caption_segments, ass_path, style=caption_style, exclude_before=start)
            vf = vf + f",subtitles={_esc_subtitles_path(ass_path)}"

        _cb(45, "Encoding")
        cmd = [
            settings.FFMPEG_BIN, "-y", "-v", "error", "-stats",
            "-ss", str(start),  # Fast seek (before input)
        ]
        
        # Add hardware decode if using NVENC for end-to-end GPU pipeline

        
        cmd.extend([
            "-i", str(source_path),
            "-t", str(dur),
            "-vf", vf,
            "-c:v", encoder,
        ])
        cmd.extend(enc_opts)
        cmd.extend([
            "-c:a", "aac", "-b:a", settings.DEFAULT_AUDIO_BITRATE,
            "-r", str(fps),
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            "-af", f"afade=t=in:st=0:d=0.3,afade=t=out:st={max(0.1, dur - 0.3)}:d=0.3",
            str(tmp_path)
        ])

        logger.info("render.start", extra={
            "clip_id": clip_id, 
            "encoder": encoder, 
            "duration": dur,
            "gpu_filters": use_gpu_filters,
            "resolution": f"{width}x{height}"
        })
        
        encode_start = time.time()
        res = subprocess.run(cmd, capture_output=True, text=True)
        encode_duration = time.time() - encode_start
        
        if res.returncode != 0:
            error_msg = res.stderr.strip()[-1500:]
            # Try software fallback if GPU encoding failed
            if encoder == "h264_nvenc":
                logger.warning("render.gpu_fallback", extra={"clip_id": clip_id, "error": error_msg[:200]})
                _cb(50, "GPU failed, retrying with software encoder")
                
                # Rebuild command with software encoder
                encoder_fallback, enc_opts_fallback, _ = "libx264", ["-preset", "fast", "-crf", "23"], False
                vf_fallback = crop_filter_for_reframing(src_w, src_h, width, height, mode, positions if mode in ("face", "dynamic") else None, crop_x, crop_y, False)
                if burn_captions and caption_segments:
                    vf_fallback = vf_fallback + f",subtitles={_esc_subtitles_path(ass_path)}"
                
                cmd_fallback = [
                    settings.FFMPEG_BIN, "-y", "-v", "error", "-stats",
                    "-ss", str(start),
                    "-i", str(source_path),
                    "-t", str(dur),
                    "-vf", vf_fallback,
                    "-c:v", encoder_fallback,
                ] + enc_opts_fallback + [
                    "-c:a", "aac", "-b:a", settings.DEFAULT_AUDIO_BITRATE,
                    "-r", str(fps),
                    "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart",
                    "-af", f"afade=t=in:st=0:d=0.3,afade=t=out:st={max(0.1, dur - 0.3)}:d=0.3",
                    str(tmp_path)
                ]
                
                res = subprocess.run(cmd_fallback, capture_output=True, text=True)
                encode_duration = time.time() - encode_start
                encoder = encoder_fallback  # Update for logging
                
            if res.returncode != 0:
                return RenderResult(ok=False, error=res.stderr.strip()[-1500:])

        if intro:
            _cb(80, "Compositing animated title")
            graphic = Path(__file__).resolve().parents[3] / "graphics" / "intro.mp4"
            if not graphic.exists():
                raise ValueError("Run Build-Title.ps1 first or disable the animated title.")
            composed = tmp_path.with_suffix(".title.mp4")
            subprocess.run([settings.FFMPEG_BIN, "-v", "error", "-y", "-i", str(tmp_path), "-i", str(graphic),
                "-filter_complex", f"[1:v]scale={min(width,height)}:-2,colorkey=0x00ff00:0.25:0.10[g];[0:v][g]overlay=eof_action=pass[v]",
                "-map", "[v]", "-map", "0:a", "-c:a", "copy", "-c:v", "libx264", "-preset", "veryfast",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(composed)], check=True)
            os.replace(composed, tmp_path)
        _cb(90, "Verifying")
        probe_info = probe(tmp_path)
        if not _verify(probe_info, width, height, dur):
            return RenderResult(ok=False, output_path=str(out_path), probe=probe_info, error="quality check failed")
        
        subprocess.run([settings.FFMPEG_BIN, "-v", "error", "-xerror", "-i", str(tmp_path),
                        "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"], check=True, capture_output=True)
        os.replace(tmp_path, out_path)
        total_duration = time.time() - render_start
        speedup = dur / encode_duration if encode_duration > 0 else 0
        
        logger.info("render.complete", extra={
            "clip_id": clip_id,
            "encoder": encoder,
            "encode_time": round(encode_duration, 2),
            "total_time": round(total_duration, 2),
            "clip_duration": dur,
            "speedup": round(speedup, 2),
            "output_size_mb": round(Path(out_path).stat().st_size / (1024 * 1024), 2)
        })
        
        _cb(100, "Completed")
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
        if abs(dur - expected_dur) > 2.5:
            return False
    except Exception:
        return False
    return True
    return out