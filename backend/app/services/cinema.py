"""Offline cutaways, depth titles and a restrained, beat-aligned underscore."""
from functools import lru_cache
import logging
import re
import subprocess
import wave
from pathlib import Path

import cv2
import numpy as np

log = logging.getLogger(__name__)
BEAT = .625
TAGS = {
    "4920823": "discipline motivation motivated strength gym exercise weights workout habits train training मेहनत",
    "4859452": "work effort push grind stronger lift lifting weight barbell challenge practice pain training",
    "9489831": "study studying learn learning student write writing notes books school homework पढ़ाई",
}


def plan(folder, segments, start, duration):
    library = []
    for path in sorted(folder.glob("*.mp4")):
        tags = TAGS.get(path.stem, path.stem.replace("_"," ").replace("-"," ").lower())
        library.append((path,set(tags.split())))
    words = [(w["start"]-start, re.sub(r"[^\w%]","",w["word"]).lower())
             for s in segments or [] for w in s.get("words",[])]
    shots = []
    for t,word in words:
        beat = round(t/BEAT)*BEAT
        if beat<2 or beat+3.25>duration or (shots and beat-shots[-1][0]<6):
            continue
        for path,tags in library:
            if word in tags and all(p!=path for _,p,_ in shots):
                shots.append((beat,path,word))
                break
        if len(shots)>=min(4,max(1,int(duration/10))):
            break
    return shots


@lru_cache(maxsize=1)
def matte_model():
    try:
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        path = hf_hub_download("Xenova/modnet","onnx/model_quantized.onnx",local_files_only=True)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 3
        return ort.InferenceSession(path,opts,providers=["CPUExecutionProvider"])
    except Exception:
        log.warning("MODNet unavailable, using clean cutaways")
        return None


def insert(path, dest, title, width, height, cancelled):
    from PIL import Image, ImageFont, ImageDraw
    stream = cv2.VideoCapture(str(path))
    rate = stream.get(cv2.CAP_PROP_FPS) or 25
    count = int(rate*3*BEAT)
    if stream.get(cv2.CAP_PROP_FRAME_COUNT)<count:
        stream.release()
        return False
    writer = cv2.VideoWriter(str(dest),cv2.VideoWriter_fourcc(*"mp4v"),rate,(width,height))
    try:
        if not writer.isOpened():
            return False
        model = matte_model() if title and title.isascii() else None
        if model:
            canvas = Image.new("L",(width,height))
            try:
                face = ImageFont.truetype("BOD_R.TTF",int(width*.21))
            except OSError:
                face = ImageFont.truetype("times.ttf",int(width*.21))
            title = title.upper()
            size = min(face.size,int(face.size*width*.91/max(1,face.getlength(title))))
            ImageDraw.Draw(canvas).text((width//2,int(height*.28)),title,255,font=face.font_variant(size=size),anchor="mm")
            lettering = np.asarray(canvas,dtype=np.float32)/255
        mask = None
        for i in range(count):
            if cancelled and cancelled():
                raise InterruptedError("Render cancelled")
            ok,frame = stream.read()
            if not ok:
                return False
            u = i/max(1,count-1)
            h,w = frame.shape[:2]
            z = max(width/w,height/h)*(1+.10*u*u*(3-2*u))
            transform = np.float32([[z,0,(width-z*w)/2],[0,z,(height-z*h)/2]])
            frame = cv2.warpAffine(frame,transform,(width,height))
            if model:
                if i%3==0:
                    x = cv2.resize(frame,(256,224))[:,:,::-1].astype(np.float32)/127.5-1
                    pred = model.run(None,{model.get_inputs()[0].name:x.transpose(2,0,1)[None]})[0].squeeze()
                    current = cv2.resize(pred,(width,height))
                    mask = current if mask is None else .76*current+.24*mask
                # Let the foreground word land before revealing its depth echo.
                reveal = max(0,min(1,(u-.39)*4))
                alpha = lettering*(1-np.clip(mask,0,1))*min(1,reveal*2,(1-u)*5)*.86
                alpha[:,int(width*reveal):] = 0
                frame = (frame+(240.-frame.astype(np.float32))*alpha[:,:,None]).astype(np.uint8)
            writer.write(frame)
        return True
    finally:
        stream.release()
        writer.release()


def score(folder, dest, duration, beats, ffmpeg):
    rate = 24000
    track = np.zeros(round(rate*duration),np.float32)
    def add(offset, samples):
        pos = max(0,round(offset*rate))
        n = min(len(samples),len(track)-pos)
        if n>0:
            track[pos:pos+n] += samples[:n]
    # D minor, suspended fourth, open fifth. Keep the center speech band clear.
    for i,t in enumerate(np.arange(0,duration,BEAT)):
        f = (73.42,58.27,87.31,65.41)[(i//4)%4]
        x = np.arange(round(rate*1.7))/rate
        env = np.exp(-3*x)*(1-np.exp(-42*x))
        add(t,.028*env*(np.sin(2*np.pi*f*x)+.47*np.sin(2*np.pi*1.5*f*x)))
        if i%2==0:
            add(t,.018*env*np.sin(2*np.pi*f*4*x))
    for name,level,offset in [("air.mp3",.068,-.38),("impact.wav",.10,0)]:
        if not (folder/name).is_file():
            continue
        raw = subprocess.run([ffmpeg,"-v","error","-i",str(folder/name),"-t","1.6","-ar",str(rate),
                              "-ac","1","-f","f32le","-"],capture_output=True,timeout=10)
        audio = np.frombuffer(raw.stdout,dtype="<f4")
        if audio.size:
            peak = np.argmax(abs(audio)) if offset else 0
            audio = audio[max(0,peak-int(rate*.38)):]
            audio = audio*level/max(.001,float(np.max(abs(audio))))
            audio *= np.minimum(1,np.arange(len(audio))[::-1]/(rate*.18))
            for beat in beats:
                add(beat+offset,audio)
    track *= np.minimum(1,np.arange(len(track))[::-1]/rate)
    with wave.open(str(dest),"wb") as wav:
        wav.setparams((1,2,rate,0,"NONE",""))
        wav.writeframes((np.clip(track,-1,1)*32767).astype("<i2").tobytes())


def compose_graph(folder,tmp,segments,start,dur,width,height,vf,options,ffmpeg,cancelled):
    shots = plan(folder,segments,start,dur)
    inputs,filters,beats = [],[],[]
    base,sep,captions = vf.partition(",subtitles=")
    filters.append("[0:v]"+base+",setpts=PTS-STARTPTS[base]")
    prev = "base"
    frame_h = round(width*.422)*2 if options.get("inset") else height
    for t,path,word in shots:
        n = len(beats)+1
        dest = tmp/f"shot{n}.mp4"
        try:
            if not insert(path,dest,word if options.get("burn_captions",True) else "",width,frame_h,cancelled):
                continue
        except InterruptedError:
            raise
        except Exception:
            log.warning("Could not prepare cutaway %s",path.name,exc_info=True)
            continue
        inputs.extend(["-i",str(dest)])
        beats.append(t)
        filters.append(f"[{n}:v]eq=contrast=1.09:saturation=0.68:brightness=-0.08,format=yuva420p,"
                       f"fade=in:st=0:d=0.10:alpha=1,fade=out:st=1.65:d=0.16:alpha=1,setpts=PTS-STARTPTS+{t}/TB[s{n}]")
        filters.append(f"[{prev}][s{n}]overlay=0:(H-h)/2:eof_action=pass:repeatlast=0[v{n}]")
        prev = f"v{n}"
    filters.append(f"[{prev}]"+("subtitles="+captions if sep else "null")+"[picture]")
    if not options.get("sound_design",True):
        return inputs+["-filter_complex",";".join(filters),"-map","[picture]","-map","0:a:0"]
    music = tmp/"score.wav"
    score(folder,music,dur,beats or [BEAT*2],ffmpeg)
    inputs.extend(["-i",str(music)])
    filters.append("[0:a:0]asetpts=PTS-STARTPTS,asplit=2[voice][key]")
    filters.append(f"[{len(beats)+1}:a][key]sidechaincompress=threshold=0.045:ratio=3:attack=12:release=250[bed]")
    filters.append(f"[voice][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:level=false:latency=1,afade=out:st={max(0,dur-.18)}:d=0.18[mix]")
    return inputs+["-filter_complex",";".join(filters),"-map","[picture]","-map","[mix]"]
