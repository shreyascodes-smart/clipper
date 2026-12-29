"""Clip rendering: FFmpeg encode, dynamic vertical reframing, caption burn-in, QC."""
import math
from functools import lru_cache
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


@lru_cache(maxsize=1)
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

def face_positions(video_path: Path, start: float, end: float, sample_every: float = 0.25,
                   conversation=None) -> List[Tuple[float, float, float]]:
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
    last_faces = {}
    speaker, switched = None, start-2
    t = start
    try:
        rate = cap.get(cv2.CAP_PROP_FPS)
        sequential = 1<=rate<=90 and sample_every<=.8
        cap.set(cv2.CAP_PROP_POS_MSEC,start*1000)
        cursor = 0
        while t <= end:
            if sequential:
                target = round((t-start)*rate)
                while cursor<target and cap.grab():
                    cursor+=1
                cursor+=1
            elif t>start:
                cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            ok, frame = cap.read()
            if not ok:
                break
            if frame.shape[1] > 480:
                frame = cv2.resize(frame, (480, round(480*frame.shape[0]/frame.shape[1])))
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = face_cascade.detectMultiScale(gray, 1.1, 4, minSize=(28, 28))
            if len(faces):
                x, y, w, h = max(faces, key=lambda r: r[2] * r[3])
                fh, fw = frame.shape[:2]
                if conversation is not None and len(faces)>=2:
                    pair = sorted(sorted(faces,key=lambda r:-int(r[2])*r[3])[:2],key=lambda r:r[0])
                    if pair[1][0]-pair[0][0]>.22*fw:
                        conversation.append((t,*[((u+s/2)/fw,(v+r/3)/fh) for u,v,s,r in pair]))
                        changes = []
                        for side,(u,v,s,r) in enumerate(pair):
                            patch = cv2.resize(gray[v:v+r,u:u+s],(48,48))
                            delta = cv2.absdiff(patch,last_faces.get(side,patch))
                            changes.append(delta[30:42,12:36].mean()-delta[12:26,10:38].mean())
                            last_faces[side]=patch
                        if speaker is None:
                            speaker = int(pair[1][2]>pair[0][2])
                        if t-switched>=1.4 and changes[1-speaker]>max(3,changes[speaker]+2):
                            speaker,switched = 1-speaker,t
                        x,y,w,h = pair[speaker]
                elif conversation is not None:
                    last_faces.clear()
                    speaker = None
                positions.append((t, (x + w / 2) / fw, (y + h / 3) / fh))
            t += sample_every
    finally:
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
        if t1-t0 > 1.5:
            out.append((t1,x1,y1))
            continue
        if dist > max_step:
            dx = dx / dist * max_step
            dy = dy / dist * max_step
        out.append((t1, x0 + dx, y0 + dy))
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
    use_gpu: bool = False,
) -> str:
    """Static crop+scale filter string for vertical 9:16 output.
    
    Args:
        use_gpu: If True, use scale_cuda instead of scale (requires NVENC)
    """
    if mode == "blur":
        return (f"split=2[bg][fg];[bg]scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
                f"crop={target_w}:{target_h},boxblur=20:2[b];[fg]scale={target_w}:{target_h}:"
                "force_original_aspect_ratio=decrease[f];[b][f]overlay=(W-w)/2:(H-h)/2")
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

    def axis(index, size, crop, limit):
        points = [(p[0], max(0, min(limit, p[index]*size-crop/2))) for p in positions]
        expr = f"{points[-1][1]:.2f}"
        for (t0, a), (t1, b) in reversed(list(zip(points, points[1:]))):
            span = max(.01, t1-t0)
            value = f"{a:.2f}+({b-a:.2f})*max(0,t-{t0:.3f})/{span:.3f}"
            expr = f"if(lt(t,{t1:.3f}),{value},{expr})"
        return expr

    x_expr = axis(1, source_w, crop_w, max_x)
    y_expr = axis(2, source_h, crop_h, max_y)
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


def caption_ass_path(segments: List[Dict[str, Any]], out_path: Path, style: str = "clean-minimal", exclude_before: float = 0.0, options=None) -> Path:
    """Generate an ASS subtitle file with word-level karaoke highlighting.

    Timestamps are re-based to clip-relative time (t - exclude_before).
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    st = CAPTION_STYLES.get(style, CAPTION_STYLES["clean-minimal"])
    options = options or {}
    st = dict(st)
    if style in ("impact","story"):
        st.update(font="Impact" if style=="impact" else "Arial", size=91 if style=="impact" else 73,
                  color="&H00FFFFFF",bold=1,align=5,marginv=0,outline=4,shadow=3)
    if options.get("font") in ("Impact","Arial","Georgia","Inter","Nirmala UI","Verdana"):
        st["font"] = options["font"]
    for key, low, high in [("size",28,108),("marginv",80,1520),("outline",0,9),("shadow",0,8)]:
        if key in options:
            st[key] = min(high,max(low,int(options[key])))
    def color(key, default):
        value = options.get(key, "")
        if re.fullmatch("#[0-9a-fA-F]{6}",value):
            return "&H00"+value[5:7]+value[3:5]+value[1:3]
        return default
    st["color"] = color("color",st["color"])
    accent = color("highlight",st["color"])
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
    if options.get("inset") or options.get("layout") in ("center","lower","behind") or options.get("finish") in ("editorial","cinema","cinema-dry"):
        from .editorial import compose
        lines.extend(compose(segments,exclude_before,options,_fmt_ass_time))
        out_path.write_text("".join(lines),encoding="utf8")
        return out_path
    if style in ("impact","story"):
        groups = []
        for seg in segments:
            for w in seg.get("words",[]):
                token = re.sub(r"[{}\\]","",w["word"]).strip()
                if not token:
                    continue
                limit = 1 if style=="impact" else 4
                if (not groups or len(groups[-1])>=limit or w["start"]-groups[-1][-1][1]>.28
                    or groups[-1][-1][2].endswith((".",",","!","?","।"))
                    or len(token)+sum(len(v[2]) for v in groups[-1])>20):
                    groups.append([])
                groups[-1].append((w["start"],w["end"],token))
        for i,g in enumerate(groups):
            a = max(0,g[0][0]-exclude_before)
            b = max(a+.06,g[-1][1]-exclude_before)
            if i+1<len(groups):
                b = min(b+.08, groups[i+1][0][0]-exclude_before)
            if b<=a:
                continue
            phrase = " ".join(x[2] for x in g).strip(" .,")
            ink = st["color"]
            if style=="impact":
                phrase = phrase.upper()
                if len(phrase)>3 and phrase not in {"YOUR","WITH","THAT","FROM","THIS","WHAT","THEY","HAVE","WILL","JUST","WHEN","DON'T","IT'S","HERE","THERE","YOURSELF","BECAUSE"}:
                    ink = color("highlight","&H0029B6FF")
            y = 1920-min(1520,max(80,int(options.get("marginv",960))))
            tags = "{\\pos(540,"+str(y)+")\\c"+ink+"&\\fad(25,32)"+("\\i1" if style=="impact" else "")+"}"
            if options.get("finish") in ("motion","smooth"):
                featured = len(phrase)>=4 and phrase.casefold() in options.get("emphasis","").casefold()
                rise = min(145,max(45,int((b-a)*450)))
                peak = 109 if featured else 102
                tags = (rf"{{\an5\move(540,{y+16},540,{y},0,{rise})\c{ink}&\fad(28,36)"
                        rf"\fscx92\fscy92\blur1.6\t(0,{rise},\blur0\fscx{peak}\fscy{peak})"
                        rf"\t({rise},{rise+95},\fscx100\fscy100)" + (r"\i1" if style=="impact" else "")+"}")
                if featured:
                    length = min(370,19*len(phrase))
                    stroke = (rf"{{\an5\pos(540,{y+56})\p1\bord0\shad0\c&H29B6FF&\fad(20,45)"
                              rf"\fscx0\t(0,{rise},\fscx100)}}m 0 0 l {length*2} 0 {length*2-10} 5 0 7")
                    lines.append(f"Dialogue: 0,{_fmt_ass_time(a)},{_fmt_ass_time(b)},Default,,0,0,0,,{stroke}\n")
            lines.append(f"Dialogue: 1,{_fmt_ass_time(a)},{_fmt_ass_time(b)},Default,,0,0,0,,{tags}{phrase}\n")
        out_path.write_text("".join(lines),encoding="utf8")
        return out_path
    for index, seg in enumerate(segments):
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
        if "highlight" in options and len(words)==1:
            parts = []
            for j in range(index//3*3, min(index//3*3+3,len(segments))):
                token = re.sub(r"[{}\\]", "", segments[j]["words"][0]["word"]).strip()
                ink = accent if j == index else st["color"]
                parts.append("{\\c"+ink+"&}"+token)
            body = " ".join(parts)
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
    options=None,
    cancelled=None,
    progress_cb: Optional[Any] = None,
) -> RenderResult:
    """Render one vertical clip: dynamic reframe + optional caption burn-in + QC."""
    import time
    options = options or {}
    def run_media(cmd, check=False, **kwargs):
        binary = kwargs.get("binary",False)
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=not binary,
                              errors=None if binary else "replace") as proc:
            while True:
                try:
                    out, err = proc.communicate(timeout=.4)
                    break
                except subprocess.TimeoutExpired:
                    if cancelled and cancelled():
                        proc.kill()
                        proc.communicate()
                        raise InterruptedError("Render cancelled")
            if check and proc.returncode:
                raise RuntimeError(err[-800:])
            return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
    render_start = time.time()
    workspace = None
    cinematic = options.get("finish") in ("cinema","cinema-dry")
    
    dirs = ensure_project_dirs(project_id)
    out_path = dirs["clips"] / f"{clip_id}.mp4"
    tmp_path = dirs["tmp"] / f"{clip_id}_tmp.mp4"
    dur = max(0.1, end - start)
    if options.get("looks"):
        from .looks import resolve
        speech = " ".join(w["word"].strip() for seg in caption_segments or [] for w in seg.get("words",[]))
        options = resolve(options,speech,dur)
        if options.get("layout")=="behind" and options.get("depth","off")=="off":
            options["depth"] = "serif"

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
        from .depth import accents, camera, titles, merge_titles
        cues = accents(caption_segments,start,dur,options.get("emphasis") or "",options.get("accent_word") or "")
        if options.get("layout")=="behind" and not cues:
            options = {**options,"layout":"center"}
        from fractions import Fraction
        try:
            source_rate = float(Fraction(video.get("avg_frame_rate","0/0"))) or fps
        except (ValueError,ZeroDivisionError):
            source_rate = fps
        camera_rate = round(min(fps,source_rate),4)
        zoom = camera(cues,options.get("zoom"),camera_rate)
        framed = height>width and (options.get("looks")=="inset" or options.get("depth","off")!="off")
        if (mode=="speaker" or options.get("finish")=="speaker-cut" or framed) and mode not in ("custom","center","duet"):
            from .speaker import speaker_filter
            window = round(width*.422)*2 if framed else height
            if src_w/src_h > width/window:
                vf = speaker_filter(source_path,start,dur,caption_segments,src_w,src_h,width,window,
                                    dirs["audio"]/"mono_16k.wav")
            else:
                vf = crop_filter_for_reframing(src_w,src_h,width,window,"center",None,crop_x,crop_y,False)
            vf += zoom
            if framed:
                vf += f",pad={width}:{height}:0:(oh-ih)/2:black"
                options = {**options,"inset":True,"duration":dur}
        elif mode in ("impact","story","face","dynamic","duet"):
            pairs = [] if mode=="duet" else None
            tracked = face_positions(source_path, start, end, .45 if pairs is not None else .65,pairs)
            positions = smooth_crop_path(tracked)
            inset = (cinematic or options.get("finish")=="editorial") and height>width
            square = mode=="story" and height>width
            frame_h = round(width*.422)*2 if inset else width if square else height
            options = {**options,"inset":inset,"duration":dur}
            dual = mode=="duet" and height>width and len(pairs)>=max(2,.65*dur/.45)
            if dual:
                panels = []
                for side in (1,2):
                    track = [(row[0]-start,*row[side]) for row in pairs]
                    track = track[::math.ceil(len(track)/28)]
                    panels.append(dynamic_crop_filter(src_w,src_h,width,height//2,track))
                vf = f"split=2[lt][rt];[lt]{panels[0]}[top];[rt]{panels[1]}[bottom];[top][bottom]vstack"
                options = {**options,"inset":False}
                inset = False
            elif reframe_mode in ("impact","story","auto", "dynamic","duet") and len(positions) >= 2:
                stride = math.ceil(len(positions)/28)
                positions = [(t-start, x, y) for t,x,y in positions[::stride]]
                dyn = dynamic_crop_filter(src_w, src_h, width, frame_h, positions)
                vf = dyn or crop_filter_for_reframing(src_w, src_h, width, height, mode, positions, crop_x, crop_y, use_gpu_filters)
            else:
                vf = crop_filter_for_reframing(src_w, src_h, width, frame_h, "face", positions, crop_x, crop_y, use_gpu_filters)
            vf += zoom
            if inset:
                vf += f",eq=brightness=-0.055:contrast=1.04,pad={width}:{height}:0:(oh-ih)/2:black"
            elif square:
                vf += f",pad={width}:{height}:0:(oh-ih)/2:black"
            elif mode=="impact" and positions:
                vf += f",scale={int(width*1.12)//2*2}:{int(height*1.12)//2*2},crop={width}:{height}"
            vf += ",setsar=1"
        else:
            vf = crop_filter_for_reframing(src_w, src_h, width, height, mode, None, crop_x, crop_y, use_gpu_filters)+zoom

        finish = options.get("finish")
        interpolation = options.get("interpolation","fast" if finish=="smooth" else "off")
        if interpolation in ("fast","flow") and fps==60:
            if source_rate < 59:
                vf += ",tpad=stop_mode=clone:stop_duration=0.15"
                vf += (",framerate=fps=60:scene=8.2:flags=scd" if interpolation=="fast" else
                       ",minterpolate=fps=60:mi_mode=mci:me_mode=bidir:me=epzs:mb_size=16:search_param=8:scd=fdiff")
        if cinematic or finish in ("natural","motion","smooth","editorial"):
            vf += ",unsharp=5:5:0.23:3:3:0,eq=contrast=1.015:saturation=1.025"
        if (burn_captions and caption_segments) or options.get("inset"):
            _cb(35, "Building captions")
            ass_path = dirs["tmp"] / f"{clip_id}.ass"
            caption_ass_path((caption_segments or []) if burn_captions else [], ass_path, style=caption_style, exclude_before=start, options=options)
            if burn_captions and options.get("depth","off")!="off" and cues:
                _cb(38,"Masking the speaker at selected words")
                events = titles(source_path,start,dur,cues,options["depth"],vf.split(",tpad=")[0],camera_rate,
                                settings.FFMPEG_BIN,run_media,_fmt_ass_time,cancelled,options.get("inset",False),options.get("typeface","book"),
                                sparse=options.get("layout")=="behind",aspect=width/height)
                if events:
                    merge_titles(ass_path,events)
                elif options.get("layout")=="behind":
                    caption_ass_path(caption_segments,ass_path,style=caption_style,exclude_before=start,options={**options,"layout":"center"})
            vf = vf + f",subtitles={_esc_subtitles_path(ass_path)}"

        graph = ["-vf",vf]
        # De-click only. A long fade here would erase consonants at both ends.
        audio_fx = ["-af", f"afade=t=in:d=0.005,afade=t=out:st={dur-.005}:d=0.005"]
        if finish=="cinema":
            import tempfile
            from .cinema import compose_graph
            _cb(40,"Mixing music and effects")
            workspace = tempfile.TemporaryDirectory(dir=dirs["tmp"])
            graph = compose_graph(Path(settings.DATA_DIR)/"cinema",Path(workspace.name),dur,vf,settings.FFMPEG_BIN)
            audio_fx = []
        _cb(45, f"Encoding with {encoder}")
        cmd = [
            settings.FFMPEG_BIN, "-y", "-v", "error", "-stats",
            "-ss", str(start),  # Fast seek (before input)
        ]
        
        # Keep decoded frames on CPU so crop and libass share a pixel format.

        
        cmd.extend([
            "-i", str(source_path),
            *graph,
            "-t", str(dur),
            "-c:v", encoder,
        ])
        cmd.extend(enc_opts)
        cmd.extend([
            "-c:a", "aac", "-b:a", settings.DEFAULT_AUDIO_BITRATE,
            "-r", str(fps),
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            *audio_fx,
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
        res = run_media(cmd, capture_output=True, text=True)
        encode_duration = time.time() - encode_start
        
        if res.returncode != 0:
            error_msg = res.stderr.strip()[-1500:]
            # Try software fallback if GPU encoding failed
            if encoder != "libx264":
                logger.warning("render.gpu_fallback", extra={"clip_id": clip_id, "error": error_msg[:200]})
                _cb(50, "GPU failed, retrying with software encoder")
                
                # Rebuild command with software encoder
                encoder_fallback, enc_opts_fallback, _ = "libx264", ["-preset", "fast", "-crf", "23"], False
                cmd_fallback = [
                    settings.FFMPEG_BIN, "-y", "-v", "error", "-stats",
                    "-ss", str(start),
                    "-i", str(source_path),
                    *graph,
                    "-t", str(dur),
                    "-c:v", encoder_fallback,
                ] + enc_opts_fallback + [
                    "-c:a", "aac", "-b:a", settings.DEFAULT_AUDIO_BITRATE,
                    "-r", str(fps),
                    "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart",
                    *audio_fx,
                    str(tmp_path)
                ]
                
                res = run_media(cmd_fallback, capture_output=True, text=True)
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
            run_media([settings.FFMPEG_BIN, "-v", "error", "-y", "-i", str(tmp_path), "-i", str(graphic),
                "-filter_complex", f"[1:v]scale={min(width,height)}:-2,colorkey=0x00ff00:0.25:0.10[g];[0:v][g]overlay=eof_action=pass[v]",
                "-map", "[v]", "-map", "0:a", "-c:a", "copy", "-c:v", "libx264", "-preset", "veryfast",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(composed)], check=True)
            os.replace(composed, tmp_path)
        voice = options.get("narration")
        if voice:
            if not re.fullmatch(r"[a-f0-9]{32}\.(mp3|wav)",voice):
                raise ValueError("Invalid narration selection")
            _cb(86,"Mixing narration with original audio")
            delay = round(max(0,float(options.get("voiceOffset",0)))*1000)
            mixed = tmp_path.with_suffix(".mixed.mp4")
            run_media([settings.FFMPEG_BIN,"-v","error","-y","-i",str(tmp_path),
                       "-i",str(dirs["audio"]/voice),"-filter_complex",
                       f"[1:a]adelay={delay}:all=1[n];[0:a][n]amix=inputs=2:duration=first:weights=0.55 1:normalize=0,alimiter=latency=1[a]",
                       "-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-movflags","+faststart",str(mixed)],check=True)
            os.replace(mixed,tmp_path)
        _cb(90, "Verifying")
        probe_info = probe(tmp_path)
        if not _verify(probe_info, width, height, dur):
            return RenderResult(ok=False, output_path=str(out_path), probe=probe_info, error="quality check failed")
        
        run_media([settings.FFMPEG_BIN, "-v", "error", "-xerror", "-i", str(tmp_path),
                        "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"], check=True, capture_output=True)
        if cancelled and cancelled():
            raise InterruptedError("Render cancelled")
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
    except InterruptedError:
        return RenderResult(ok=False,error="Render cancelled")
    except Exception as exc:  # noqa
        logger.exception("render.failed", extra={"clip_id": clip_id})
        return RenderResult(ok=False, error=str(exc))
    finally:
        for scratch in (tmp_path, tmp_path.with_suffix(".title.mp4"),
                        tmp_path.with_suffix(".mixed.mp4"), dirs["tmp"]/f"{clip_id}.ass"):
            try:
                scratch.unlink(missing_ok=True)
            except OSError:
                logger.warning("Could not remove render scratch %s", scratch)
        if workspace:
            workspace.cleanup()


def _verify(probe_info: Dict[str, Any], width: int, height: int, expected_dur: float) -> bool:
    streams = probe_info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    if int(video.get("width", 0) or 0) != width or int(video.get("height", 0) or 0) != height:
        return False
    if video.get("codec_name")!="h264" or audio.get("codec_name")!="aac":
        return False
    try:
        dur = float(probe_info.get("format", {}).get("duration", 0) or 0)
        av_gap = abs(float(audio["duration"]) - float(video["duration"]))
        if abs(dur - expected_dur) > .5 or av_gap > .25:
            return False
    except Exception:
        return False
    return True
