"""Rebuild a clean, speaker-framed plate only when an editor requests layers."""
import hashlib
import json
import os
import re
import uuid
from pathlib import Path
from threading import Lock

from .depth import accents
from .editorial import compose
from .looks import FONTS, resolve
from .rendering import render_clip
from .studio import Edit, initial

_build = Lock()


def plan(clip, dirs, words, opts, key):
    start, dur = clip.start_time, clip.end_time-clip.start_time
    segments = [{"words": words}]
    cues = accents(segments,start,dur,opts.get("emphasis") or "",opts.get("accent_word") or "")
    layers = []
    fonts = {f[0]:k for k,f in FONTS.items()}

    def add(a,b,text,y,font,size,color,animation,kind="caption",x=50):
        if min(b,dur)-max(a,0)>.025 and text.strip():
            layers.append(dict(a=max(a,0),b=min(b,dur),text=text[:240],kind=kind,
                y=y/19.2,x=x,font=font,size=max(1,min(22,size/10.8)),color=color,animation=animation))

    def capture(a,b,tags,body):
        # Read only the controlled drawing commands emitted by editorial.compose.
        if r"\iclip" in tags:
            return
        pos = re.search(r"\\(?:pos|move)\((\d+),(\d+)(?:,(\d+),(\d+))?",tags)
        if not pos:
            return
        x,y = int(pos[3] or pos[1]),int(pos[4] or pos[2])
        ink = re.search(r"\\c&H([A-Fa-f0-9]{6})",tags)
        color = "#"+bytes.fromhex(ink[1])[::-1].hex() if ink else "#ffffff"
        if r"\p1" in tags:
            vertical = "l 4 0" in body
            width = re.search(r"l (\d+) 0",body)
            if not vertical and x!=540:
                x += int(width[1])/2 if width else 218
            add(a,b,"│" if vertical else "━━━━",y+20 if vertical else y,
                "modern",48 if vertical else 65,color,"rise" if vertical else "wipe","title",x/10.8)
            return
        font = re.search(r"\\fn([^\\]+)",tags)
        size = re.search(r"\\fs(\d+)",tags)
        text = re.sub(r"\{[^}]*\}","",body)
        animation = "rise" if pos[3] else "snap" if r"\fscx" in tags else "fade" if r"\fad" in tags else "none"
        add(a,b,text,y,fonts.get(font[1],"classic") if font else "book",
            int(size[1]) if size else 72,color,animation,"title" if b-a<.055 else "caption")

    if opts.get("burn_captions",True):
        if opts.get("layout") in ("center","lower","behind") or opts.get("inset"):
            layout = opts.get("layout")
            if layout=="behind" and not cues:
                layout="center"
            compose(segments,start,{**opts,"layout":layout,"duration":dur},str,capture)
        else:
            layers.extend(initial(clip,dirs["base"]).layers)
        if opts.get("depth","off")!="off":
            for t,word in cues:
                add(t,t+1.15,word.upper(),550,"bodoni",150,"#fff0cf","rise","title")
    if opts.get("intro"):
        add(0,2,"IN FOCUS",500,"heavy",102,"#ffffff","snap","title")

    points = {0:1,dur:1}
    zoom = opts.get("zoom")
    if cues and zoom in ("soft","punch"):
        span,peak = (2.3,1.078) if zoom=="soft" else (1.45,1.17)
        for t,_ in cues:
            center=t+.32
            points.update({max(0,center-span):1,center:peak,min(dur,center+span):1})
    elif cues and zoom=="glide":
        stop=min(dur,cues[-1][0]+.25)
        points.update({max(0,stop-3.4):1,stop:1.096,dur:1.096})
    elif cues and zoom=="drift":
        points.update({0:1.068,min(dur,4):1})
    keys=[dict(t=t,z=z) for t,z in sorted(points.items()) if 0<t<dur]
    return Edit(generated=key,separated=True,layers=layers,scenes=[
        dict(a=0,b=dur,gain=1,zoom=points[0],endZoom=points[dur],keys=keys,ease="smooth")])


def prepare(clip,source,dirs,pinned):
    opts=clip.settings or {}
    words=opts.get("edited_words")
    if words is None:
        words=[w for s in opts.get("caption_segments") or [] for w in s.get("words",[s])]
        for name in ("words_edited.json","words.json"):
            file=dirs["transcripts"]/name
            if file.exists() and (not words or name=="words_edited.json"):
                words=json.loads(file.read_text(encoding="utf8"))["words"]
                break
    words=[w for w in words if w["end"]>clip.start_time and w["start"]<clip.end_time]
    opts=resolve(opts," ".join(w["word"].strip() for w in words),clip.duration)
    if opts.get("layout")=="behind" and opts.get("depth","off")=="off":
        opts={**opts,"depth":"serif"}
    inset=clip.height>clip.width and (opts.get("looks")=="inset" or opts.get("depth","off")!="off"
        or opts.get("finish") in ("cinema","cinema-dry","editorial"))
    key=hashlib.sha256(("layers-v1:"+pinned.generated).encode()).hexdigest()[:32]
    edit=plan(clip,dirs,words,{**opts,"inset":inset},key)
    dest=dirs["previews"]/f"base-{key}.mp4"
    with _build:
        if not dest.exists():
            result=render_clip(clip.project_id,uuid.uuid4().hex,source,clip.start_time,clip.end_time,
                clip.width,clip.height,clip.fps,opts.get("reframe_mode","auto"),
                [dict(words=[w],start=w["start"],end=w["end"]) for w in words],
                crop_x=opts.get("crop_x"),crop_y=opts.get("crop_y"),burn_captions=False,
                options={**opts,"zoom":"off"})
            if not result.ok:
                raise ValueError(result.error)
            plate=Path(result.output_path)
            try:
                os.replace(plate,dest)
            finally:
                plate.unlink(missing_ok=True)
    return edit
