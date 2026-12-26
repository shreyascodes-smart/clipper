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


class Key(BaseModel):
    t: float = Field(ge=0,le=3600)
    z: float = Field(ge=1,le=2)


class Scene(BaseModel):
    keys: list[Key] = Field(default_factory=list,max_length=32)
    ease: Literal["linear","smooth","in","out","hold"]="linear"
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
    font: str = Field(pattern=r"^(book|modern|classic|condensed|franklin|bodoni|heavy|grotesk|italic|hindi|[a-f0-9]{32})$")
    animation: Literal["none","fade","rise","snap","wipe"] = "fade"


class Media(BaseModel):
    file: str = Field(pattern=r"^[a-f0-9]{32}\.(mp4|webm|mp3|m4a|wav|png|jpg|jpeg)$")
    name: str = Field(max_length=255)
    kind: Literal["image","video","audio"]
    audio: bool
    length: float = Field(gt=0,le=86400)
    a: float = Field(ge=0)
    b: float = Field(gt=0)
    skip: float = Field(default=0,ge=0)
    x: float = Field(default=50,ge=0,le=100)
    y: float = Field(default=50,ge=0,le=100)
    size: float = Field(default=60,ge=5,le=150)
    opacity: float = Field(default=1,ge=0,le=1)
    gain: float = Field(default=1,ge=0,le=1)
    fade: float = Field(default=0,ge=0,le=10)
    mute: bool=False
    solo: bool=False
    hidden: bool=False


class Edit(BaseModel):
    separated: bool = False
    generated: str = Field(default="",pattern=r"^([a-f0-9]{32})?$")
    media: list[Media] = Field(default_factory=list,max_length=16)
    master: float = Field(default=1,ge=0,le=1)
    sourceGain: float = Field(default=1,ge=0,le=1)
    sourceMute: bool=False
    sourceSolo: bool=False
    fast: bool=False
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
        if any(m.b<=m.a or m.b>self.duration+.05 or m.skip+m.b-m.a>m.length+.05 for m in self.media):
            raise ValueError("Media outside timeline or asset")
        for s in self.scenes:
            times=[s.a,*[k.t for k in s.keys],s.b]
            if any(b<=a for a,b in zip(times,times[1:])):
                raise ValueError("Camera keys must be ordered inside their scene")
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


def generated_base(clip,dirs):
    """Pin the render so future re-renders cannot change timeline drafts."""
    source=Path(clip.output_path or "")
    if not source.is_file():
        return None
    key=hashlib.sha256(f"{clip.id}:{source.stat().st_mtime_ns}:{source.stat().st_size}".encode()).hexdigest()[:32]
    path=dirs["previews"]/f"base-{key}.mp4"
    if not path.exists():
        from .exports import link
        try:
            link(source,path)
        except FileExistsError:
            pass
    return Edit(generated=key,scenes=[dict(a=0,b=clip.duration,gain=1,zoom=1,endZoom=1)],layers=[])


def preview(clip,source,generated=""):
    dirs = ensure_project_dirs(clip.project_id)
    start,dur = clip.start_time,clip.end_time-clip.start_time
    token = hashlib.sha256(f"{source.stat().st_mtime_ns}:{start}:{dur}".encode()).hexdigest()[:20]
    path = dirs["previews"]/f"studio-{token}.mp4"
    if generated:
        path=dirs["previews"]/f"base-{generated}.mp4"
    elif not path.exists():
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
    from .looks import FONTS
    fonts = {key:v[0] for key,v in FONTS.items()}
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
        scale = {"snap":r"\fscx88\fscy88\t(0,140,\fscx100\fscy100)",
                 "wipe":r"\fscx1\t(0,230,\fscx100)"}.get(row.animation,"")
        tags = rf"{{\an5{pos}\fn{fonts[row.font]}\fs{row.size*w/100:.2f}\c&H{color}&{fade}{scale}}}"
        text = re.sub(r"[{}\\\r]","",row.text).replace("\n",r"\N")
        lines.append(f"Dialogue: {int(row.kind=='title')},{_fmt_ass_time(row.a)},{_fmt_ass_time(row.b)},Default,,0,0,0,,{tags}{text}\n")
    path.write_text("".join(lines),encoding="utf8")


def curve(s,fps):
    points=[(s.a,s.zoom),*((k.t,k.z) for k in s.keys),(s.b,s.endZoom)]
    expr=str(s.endZoom)
    for (a,x),(b,y) in reversed(list(zip(points,points[1:]))):
        p=f"clip((on/{fps}-{a-s.a})/{b-a},0,1)"
        f={"linear":p,"smooth":f"(1-cos(PI*{p}))/2","in":f"pow({p},2)",
           "out":f"(1-pow(1-{p},2))","hold":"0"}[s.ease]
        expr=f"if(lt(on/{fps},{b-s.a}),{x}+({y-x})*{f},{expr})"
    return expr


def composite(edit,dirs,inputs,filters,w,h):
    picture="v"
    solo=edit.sourceSolo or any(m.audio and m.solo for m in edit.media)
    gain=0 if edit.sourceMute or (solo and not edit.sourceSolo) else edit.sourceGain
    filters.append(f"[a]aformat=channel_layouts=stereo,volume={gain}[main]")
    audio=["[main]"]
    for i,m in enumerate(edit.media):
        n=len(edit.scenes)+i
        duration=m.b-m.a
        path=dirs["base"]/"media"/m.file
        if not path.is_file():
            raise ValueError("Missing project media")
        if m.kind=="image":
            inputs.extend(["-loop","1","-framerate","2"])
        else:
            inputs.extend(["-ss",str(m.skip)])
        inputs.extend(["-t",str(duration),"-threads","2","-i",str(path)])
        if m.kind!="audio" and not m.hidden:
            width=max(2,round(w*m.size/200)*2)
            filters.append(f"[{n}:v]scale={width}:-2,setsar=1,format=rgba,colorchannelmixer=aa={m.opacity},settb=AVTB,setpts=PTS-STARTPTS+{m.a}/TB[p{i}]")
            filters.append(f"[{picture}][p{i}]overlay=x=W*{m.x/100}-w/2:y=H*{m.y/100}-h/2:"
                           f"enable='between(t,{m.a},{m.b})':eof_action=repeat[stack{i}]")
            picture=f"stack{i}"
        if m.audio and not m.mute and (not solo or m.solo):
            f=min(m.fade,duration/2)
            fade=f",afade=in:d={f},afade=out:st={duration-f}:d={f}" if f else ""
            filters.append(f"[{n}:a]asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
                           f"volume={m.gain}{fade},adelay={round(m.a*1000)}:all=1[m{i}]")
            audio.append(f"[m{i}]")
    filters.append("".join(audio)+f"amix=inputs={len(audio)}:duration=first:normalize=0,volume={edit.master},"
                   "alimiter=limit=0.97:level=false:latency=1[mix]")
    return picture


def render(edit,project_id,clip_id,source,start,end,w,h,fps,report,cancelled):
    dirs = ensure_project_dirs(project_id)
    if edit.generated:
        source=dirs["previews"]/f"base-{edit.generated}.mp4"
        start,end=0,end-start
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
                # Discard unused landscape pixels before upscaling to portrait.
                fit = f"crop='min(iw,ih*{w}/{ih})':'min(ih,iw*{ih}/{w})',scale={w}:{ih}"
            zoom = ""
            if s.keys or s.zoom!=1 or s.endZoom!=1:
                z = curve(s,fps)
                coords = [f"'{axis}*(0.5{sign}0.5/{z})'" for sign,axis in
                           zip("--+--+++", "WHWHWHWH")]
                zoom = ",perspective="+":".join(coords)+":eval=frame"
            filters.append(f"[{i}:v]setpts=PTS-STARTPTS,fps={fps},{fit}{zoom},pad={w}:{h}:0:(oh-ih)/2,setsar=1[v{i}]")
            filters.append(f"[{i}:a]asetpts=PTS-STARTPTS,volume={s.gain},aresample=48000[a{i}]")
            tracks.append(f"[v{i}][a{i}]")
        filters.append("".join(tracks)+f"concat=n={len(tracks)}:v=1:a=1[v][a]")
        picture=composite(edit,dirs,inputs,filters,w,h)
        if edit.layers:
            filters.append(f"[{picture}]subtitles={_esc_subtitles_path(ass)}:fontsdir={_esc_subtitles_path(fonts)}[out]")
            picture="out"
        script=Path(temp)/"graph.txt"
        script.write_text(";\n".join(filters),encoding="utf8")
        encoder,opts,_ = choose_encoder()
        if edit.fast and encoder in ("h264_nvenc","libx264"):
            opts=list(opts)
            opts[opts.index("-preset")+1]="p2" if encoder=="h264_nvenc" else "veryfast"
        report(35,"Encoding edited version")
        for codec,args in [(encoder,opts),("libx264",["-preset","fast","-crf","19"])]:
            cmd = [settings.FFMPEG_BIN,"-v","error","-y",*inputs,"-filter_complex_script",str(script),
                   "-map",f"[{picture}]","-map","[mix]","-c:v",codec,*args,"-pix_fmt","yuv420p","-c:a","aac",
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
