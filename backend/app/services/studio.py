"""Non-destructive clip timeline. All edit times are seconds from the source in-point."""
import hashlib
import json
import os
import re
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field, model_validator

from .editorial import phrases, display_words
from .rendering import (RenderResult, _esc_subtitles_path, _fmt_ass_time, _verify,
                        choose_encoder, probe, settings)
from .storage import ensure_project_dirs


class Scene(BaseModel):
    a: float = Field(ge=0,le=3600)
    b: float = Field(gt=0,le=3600)
    gain: float = Field(ge=0,le=1)
    zoom: float = Field(ge=1,le=2)
    endZoom: float = Field(ge=1,le=2)


class Layer(BaseModel):
    kind: Literal["caption","title"]
    text: str = Field(max_length=240)
    a: float = Field(ge=0)
    b: float = Field(gt=0)
    x: float = Field(ge=0,le=100)
    y: float = Field(ge=0,le=100)
    size: float = Field(ge=1,le=22)
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    font: str = Field(pattern=r"^(book|modern|classic|[a-f0-9]{32})$")
    animation: Literal["none","fade","rise"] = "fade"


class Edit(BaseModel):
    scenes: list[Scene] = Field(min_length=1,max_length=64)
    layers: list[Layer] = Field(max_length=1200)
    framing: Literal["fill","fit","inset"]="fill"

    @property
    def duration(self):
        return sum(s.b-s.a for s in self.scenes)

    @model_validator(mode="after")
    def validate_times(self):
        if self.duration>3600 or any(s.b-s.a<.099 for s in self.scenes):
            raise ValueError("Invalid scene duration")
        if any(l.b<=l.a or l.b>self.duration+.05 for l in self.layers):
            raise ValueError("Text outside timeline")
        return self


def initial(clip,base):
    opts = clip.settings or {}
    if opts.get("studio"):
        return Edit.model_validate(opts["studio"])
    words = opts.get("edited_words")
    if words is None:
        for name in ("words_edited.json","words.json"):
            file = base/"transcripts"/name
            if file.exists():
                words = json.loads(file.read_text(encoding="utf8"))["words"]
                break
    start,end = clip.start_time,clip.end_time
    timed = [(max(0,w["start"]-start),min(end,w["end"])-start,w["word"].strip())
             for w in words or [] if w["end"]>start and w["start"]<end and w["end"]>w["start"]]
    font = opts.get("typeface","book")
    layers = [dict(kind="caption",text=" ".join(w[2] for w in group),a=group[0][0],
                   b=group[-1][1],x=50,y=65 if opts.get("layout")=="lower" else 50,
                   size=6.2,color="#fffaf1",font=font if font in ("book","modern","classic") else "book")
              for group in phrases(display_words(timed))] if opts.get("burn_captions",True) else []
    inset = clip.height>clip.width and opts.get("finish") in ("cinema","cinema-dry","editorial")
    return Edit(scenes=[dict(a=0,b=end-start,gain=1,zoom=1,endZoom=1)],
                layers=layers,framing="inset" if inset else "fill")


def preview(clip,source):
    dirs = ensure_project_dirs(clip.project_id)
    start,dur = clip.start_time,clip.end_time-clip.start_time
    token = hashlib.sha256(f"{source.stat().st_mtime_ns}:{start}:{dur}".encode()).hexdigest()[:20]
    path = dirs["previews"]/f"studio-{token}.mp4"
    if not path.exists():
        dest = dirs["tmp"]/f"{uuid.uuid4().hex}.mp4"
        try:
            subprocess.run([settings.FFMPEG_BIN,"-v","error","-ss",str(start),"-i",str(source),
                "-t",str(dur),"-vf","scale=960:540:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1",
                "-c:v","libx264","-preset","veryfast","-crf","20","-pix_fmt","yuv420p",
                "-c:a","aac","-movflags","+faststart",str(dest)],check=True,timeout=240)
            if not path.exists():
                os.replace(dest,path)
        finally:
            dest.unlink(missing_ok=True)
    data = subprocess.check_output([settings.FFMPEG_BIN,"-v","error","-i",str(path),"-vn",
        "-ac","1","-ar","8000","-f","f32le","-"],timeout=30)
    samples = np.frombuffer(data,dtype="<f4")
    peaks = [float(np.max(np.abs(chunk),initial=0)) for chunk in np.array_split(samples,600)]
    return path.name,peaks


def font_info(path):
    from fontTools.ttLib import TTFont
    from PIL import ImageFont
    with TTFont(path) as face:
        name = face["name"].getBestFamilyName()
        if not name or not re.fullmatch(r"[\w .'-]{1,90}",name) or not face.getBestCmap():
            raise ValueError("Unsupported font family")
    ImageFont.truetype(str(path),32)
    return name


def write_ass(edit,folder,path,w,h):
    fonts = {"book":"Baskerville Old Face","modern":"Gill Sans MT","classic":"Garamond"}
    lines = [f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
ScaledBorderAndShadow: yes
WrapStyle: 2
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,Arial,48,&H00FFFFFF,&H00FFFFFF,&H80000000,&H90000000,0,0,0,0,100,100,0,0,1,0,1,5,0,0,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""]
    for row in edit.layers:
        if row.font not in fonts:
            fonts[row.font]=font_info(folder/(row.font+".ttf"))
        x,y = round(row.x*w/100),round(row.y*h/100)
        c = row.color
        color = c[5:7]+c[3:5]+c[1:3]
        pos = rf"\move({x},{y+round(.02*h)},{x},{y},0,180)" if row.animation=="rise" else rf"\pos({x},{y})"
        fade = "" if row.animation=="none" else r"\fad(80,80)"
        tags = rf"{{\an5{pos}\fn{fonts[row.font]}\fs{row.size*w/100:.2f}\c&H{color}&{fade}}}"
        text = re.sub(r"[{}\\\r]","",row.text).replace("\n",r"\N")
        lines.append(f"Dialogue: {int(row.kind=='title')},{_fmt_ass_time(row.a)},{_fmt_ass_time(row.b)},Default,,0,0,0,,{tags}{text}\n")
    path.write_text("".join(lines),encoding="utf8")


def render(edit,project_id,clip_id,source,start,end,w,h,fps,report,cancelled):
    dirs = ensure_project_dirs(project_id)
    if any(s.b>end-start+.05 for s in edit.scenes):
        raise ValueError("Scene exceeds source bounds")
    with tempfile.TemporaryDirectory(dir=dirs["tmp"]) as temp:
        ass = Path(temp)/"layers.ass"
        dest = Path(temp)/"output.mp4"
        fonts = dirs["base"]/"fonts"
        fonts.mkdir(exist_ok=True)
        write_ass(edit,fonts,ass,w,h)
        report(12,"Compositing timeline")
        filters,inputs,tracks = [],[],[]
        for i,s in enumerate(edit.scenes):
            length = s.b-s.a
            inputs.extend(["-ss",str(start+s.a),"-t",str(length),"-threads","2","-i",str(source)])
            ih = min(h,round(w*.422)*2) if edit.framing=="inset" else h
            if edit.framing=="fit":
                fit = f"scale={w}:{ih}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{ih}:(ow-iw)/2:(oh-ih)/2"
            else:
                fit = f"scale={w}:{ih}:force_original_aspect_ratio=increase,crop={w}:{ih}"
            zoom = ""
            if s.zoom!=1 or s.endZoom!=1:
                z = f"({s.zoom}+({s.endZoom-s.zoom})*min(1,on/{length*fps}))"
                coords = [f"'{axis}*(0.5{sign}0.5/{z})'" for sign,axis in
                           zip("--+--+++", "WHWHWHWH")]
                zoom = ",perspective="+":".join(coords)+":eval=frame"
            filters.append(f"[{i}:v]setpts=PTS-STARTPTS,fps={fps},{fit}{zoom},pad={w}:{h}:0:(oh-ih)/2,setsar=1[v{i}]")
            filters.append(f"[{i}:a]asetpts=PTS-STARTPTS,volume={s.gain},aresample=48000[a{i}]")
            tracks.append(f"[v{i}][a{i}]")
        filters.append("".join(tracks)+f"concat=n={len(tracks)}:v=1:a=1[v][a]")
        filters.append(f"[v]subtitles={_esc_subtitles_path(ass)}:fontsdir={_esc_subtitles_path(fonts)}[out]")
        encoder,opts,_ = choose_encoder()
        report(35,"Encoding edited version")
        for codec,args in [(encoder,opts),("libx264",["-preset","fast","-crf","19"])]:
            cmd = [settings.FFMPEG_BIN,"-v","error","-y",*inputs,"-filter_complex",";".join(filters),
                   "-map","[out]","-map","[a]","-c:v",codec,*args,"-pix_fmt","yuv420p","-c:a","aac",
                   "-movflags","+faststart",str(dest)]
            with subprocess.Popen(cmd,stderr=subprocess.PIPE) as proc:
                while True:
                    try:
                        _,error = proc.communicate(timeout=.5)
                        break
                    except subprocess.TimeoutExpired:
                        if cancelled():
                            proc.kill()
                            proc.communicate()
                            return RenderResult(False,error="Cancelled")
            if not proc.returncode or codec=="libx264":
                break
        if proc.returncode:
            return RenderResult(False,error=error.decode(errors="replace")[-800:])
        report(90,"Checking timeline duration")
        info = probe(dest)
        if not _verify(info,w,h,edit.duration):
            return RenderResult(False,error="Export timing check failed")
        out = dirs["clips"]/f"{clip_id}.mp4"
        os.replace(dest,out)
        return RenderResult(True,str(out),info)
