"""Sparse source-frame portrait masks and speech-timed camera moves."""
import logging
import re
from functools import lru_cache
from threading import Lock

import cv2
import numpy as np


def accents(segments, start, duration, emphasis, custom=""):
    """Select distinct words, honoring a manually chosen transcript word."""
    preferred = set(re.findall(r"[\w\u0900-\u0963]+", emphasis.casefold()))
    target = custom.strip().casefold()
    choices = []
    stop = set("""absolutely extremely consistently everywhere literally probably basically
        sometimes obviously definitely exactly because would could should their about these
        those there's before thing things really going something where which what there
        they're being that's you're having every still actually people think gotta don't gonna
        whatever without myself understand another anything everything somebody everyone
        through always first doing guess question right maybe called course remember around
        during person saying getting again different started little today minutes seconds years
        pretty talking happened somehow yourself मतलब लेकिन क्योंकि""".split())
    for seg in segments or []:
        for word in seg.get("words",[]):
            text = re.sub(r"[^\w\u0900-\u0963%'-]", "", word["word"]).strip("-'")
            token = text.casefold()
            at = word["start"]-start
            if not 0<=at<duration-.65 or not text or len(text)>16:
                continue
            if target:
                if token!=target:
                    continue
            elif token in stop:
                continue
            elif len(text)<5 and token not in {"fear","mind","win","work","quit","pain","risk","life","डर","जीत","हार"}:
                continue
            score = (9*(token in preferred)+min(8,len(text))+5*(token in {"mind","focus","present","attention","discipline","learn","losing","winning","failure","fear","motivation","motivated","dopamine","brain","stress","memory","action","sleep","control"})+
                     min(3,4*(word["end"]-word["start"]))+2*bool(re.search(r"\d",text)))
            if token in {"comfort","comfortable","uncomfortable","success","failure","fear","mind","win","work","quit","pain","risk","life","डर","जीत","हार"}:
                score+=10
            choices.append((score,at,text))
    picked = []
    for _,t,text in sorted(choices,reverse=True):
        if any(abs(a-t)<8 or old.casefold()==text.casefold() for a,old in picked):
            continue
        picked.append((t,text))
        if len(picked)>=min(4,max(1,int(duration/10))):
            break
    return sorted(picked)


def camera(cues, strength, fps):
    if not cues or strength not in ("soft","punch","glide","drift"):
        return ""
    # Perspective interpolates fractional source coordinates, avoiding crop jitter.
    peak,span = (.036,2.3) if strength=="soft" else (.074,1.45)
    z = "+".join(f"{peak}*(1+cos(PI*min(1,abs(on/{fps}-{t+.32:.3f})/{span})))/2"
                 for t,_ in cues)
    if strength in ("glide","drift"):
        # A single eased push into the last accent or a gentle opening reveal.
        end = max(1.2,cues[-1][0]+.25)
        span = min(3.4,end)
        z = (f".022*(1-cos(PI*clip((on/{fps}-{end-span:.3f})/{span:.3f},0,1)))"
             if strength=="glide" else f".016*(1+cos(PI*min(1,on/{fps}/4)))")
    corners = [f"{axis}*({base}{sign}({z}))" for base,sign,axis in
               [(0,"+","W"),(0,"+","H"),(1,"-","W"),(0,"+","H"),
                (0,"+","W"),(1,"-","H"),(1,"-","W"),(1,"-","H")]]
    return f",fps={fps},perspective=" + ":".join("'"+x+"'" for x in corners)+":eval=frame"


_load = Lock()


def model():
    with _load:
        return _session()


@lru_cache(maxsize=1)
def _session():
    import onnxruntime as ort
    from huggingface_hub import hf_hub_download
    path = hf_hub_download("Xenova/modnet","onnx/model.onnx",local_files_only=True)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 3
    providers = ["CPUExecutionProvider"]
    if "CUDAExecutionProvider" in ort.get_available_providers():
        from .transcription import available_device
        if available_device()=="cuda":
            providers.insert(0,("CUDAExecutionProvider",{"gpu_mem_limit":768*1024*1024,
                "cudnn_conv_algo_search":"HEURISTIC","arena_extend_strategy":"kSameAsRequested"}))
    try:
        session = ort.InferenceSession(path,opts,providers=providers)
    except Exception:
        session = ort.InferenceSession(path,opts,providers=["CPUExecutionProvider"])
    logging.getLogger(__name__).info("Portrait backend %s", session.get_providers()[0])
    return session


def silhouette(mask):
    binary = (mask>.34).astype("uint8")
    binary = cv2.dilate(binary,np.ones((3,3),np.uint8))
    if not .025<binary.mean()<.88:
        return ""
    paths = []
    for c in cv2.findContours(binary,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
        if cv2.contourArea(c)<300:
            continue
        p = cv2.approxPolyDP(c,.8,True).reshape(-1,2)
        coords = [f"{round(x*1080/256)} {round(y*1920/448)}" for x,y in p]
        paths.append("m "+coords[0]+" l "+" ".join(coords[1:]+coords[:1]))
    return " ".join(paths)


def placement(masks, word, face, inset):
    """Fit actual letter ink against the moving subject, keeping one position per cue."""
    from PIL import Image, ImageDraw
    from .editorial import typeface
    font,metric=typeface(face)
    if metric is None or not masks:
        return None
    # Work on the same 256 x 448 grid as the portrait masks. libass scales
    # font size to the complete line height, including the descender.
    left,top,right,bottom=metric.getbbox(word)
    if right<=left or bottom<=top:
        return None
    raster=Image.new("L",(right-left,bottom-top))
    ImageDraw.Draw(raster).text((-left,-top),word,font=metric,fill=255)
    line=sum(metric.getmetrics())
    subjects=np.stack([cv2.dilate((m>.34).astype("uint8"),np.ones((3,3),np.uint8)) for m in masks])
    best=None
    edge=538 if inset else 70
    # Large top headline, then smaller side placements in the negative space.
    for center,width,height in [(540,900,285),(540,850,215),(540,790,148),
                                 (303,420,152),(777,420,152),(269,344,122),(811,344,122),
                                 (237,298,120),(843,298,120)]:
        sy=min(height/(bottom-top),width/(right-left)*1.85)
        sx=min(width/(right-left),sy*1.1)
        w,h=round((right-left)*sx*256/1080),round((bottom-top)*sy*448/1920)
        if h<19 or w<len(word)*6:
            continue
        ink=cv2.resize(np.asarray(raster),(w,h),interpolation=cv2.INTER_AREA)>64
        if not ink.any():
            continue
        x=round(center*256/1080)-w//2
        for margin in ((45,80) if center==540 else (85,165,235)):
            y=round((edge+margin)*448/1920)
            crop=subjects[:,y:y+h,x:x+w]
            covered=(crop*ink).sum(axis=1)
            # Limit both total loss and the worst letter-sized strip.
            loss=covered.sum(axis=1)/ink.sum()
            if loss.max()>.23:
                continue
            step=max(4,w//len(word))
            starts=np.arange(0,w,step)
            counts=np.add.reduceat(ink.sum(axis=0),starts)
            worst=(np.add.reduceat(covered,starts,axis=1)/np.maximum(counts,1)).max()
            if worst>(.45 if center==540 else .23):
                continue
            score=w*h*(1-loss.mean())-margin
            if best is None or score>best[0]:
                cy=round(edge+margin+(line/2-top)*sy)
                best=(score,(font,center,cy,round(line*sy),round(100*sx/sy)))
    return best[1] if best else None


def titles(source, start, duration, cues, style, vf, fps, ffmpeg, run, stamp, cancelled, inset=False, face="book", sparse=False):
    if not cues or style not in ("serif","bold","outline"):
        return []
    try:
        session = model()
    except Exception:
        logging.getLogger(__name__).warning("Portrait model unavailable. Using readable fallback.")
        session=None
    events = []
    for t,word in cues:
        a = max(0,t-.15)
        length = min(1.55,duration-a)
        # Match crop and zoom timing in the final graph while decoding only this cue.
        timed = vf.replace("on/",f"(on+{a*fps:.4f})/")
        filters = f"setpts=PTS-STARTPTS+{a:.4f}/TB,{timed},setpts=PTS-STARTPTS,fps=15,scale=256:448"
        result = run([ffmpeg,"-v","error","-ss",str(start+a),"-t",str(length),"-i",str(source),
                      "-an","-vf",filters,"-pix_fmt","rgb24","-f","rawvideo","-"],binary=True)
        if result.returncode:
            raise RuntimeError(result.stderr.decode(errors="replace")[-600:])
        frames = np.frombuffer(result.stdout,np.uint8).reshape(-1,448,256,3)
        key=face if style=="serif" else "condensed"
        if re.search("[\u0900-\u097f]",word):
            key="hindi"
        word = word.upper()
        masks = []
        for frame in frames if session else []:
            if cancelled and cancelled():
                raise InterruptedError("Render cancelled")
            picture = frame[118:330] if inset else frame
            if inset:
                picture = cv2.resize(picture,(384,320))
            x = picture.astype(np.float32).transpose(2,0,1)[None]/127.5-1
            mask = session.run(None,{session.get_inputs()[0].name:x})[0].squeeze()
            masks.append(np.pad(cv2.resize(mask,(256,212)),((118,118),(0,0))) if inset else mask)
        paths=[silhouette(mask) for mask in masks]
        fit=placement(masks,word,key,inset) if paths and all(paths) else None
        if not fit:
            # Other layouts already have foreground captions. Behind-only
            # needs its own readable line when the speaker fills the frame.
            if sparse:
                from .editorial import typeface
                font,metric=typeface("hindi" if key=="hindi" else "condensed")
                size=min(146,int(84000/max(1,metric.getlength(word) if metric else len(word)*80)))
                tags=rf"{{\an5\pos(540,{1220 if inset else 1390})\fn{font}\fs{size}\bord3\3c&H101010&\c&HFFFFFF&\fad(85,110)}}"
                events.append(f"Dialogue: 2,{stamp(a)},{stamp(a+length)},Default,,0,0,0,,{tags}{word}\n")
            continue
        font,x,y,size,scale=fit
        ink=(r"\1a&HFF&\3c&HF8F8FF&\bord4" if style=="outline" else
             r"\1c&HF7FAFF&\3c&H101010&\bord2")
        for i,path in enumerate(paths):
            seconds = i/15
            fade = max(0,min(1,(seconds+.04)/.14,(length-seconds)/.16))
            alpha = round(255*(1-fade))
            tags = (rf"{{\an5\pos({x},{y})\fn{font}\fs{size}\fscx{scale}\b0\i0\shad2\4c&H101010&\alpha&H{alpha:02X}&"
                    rf"{ink}\iclip({path})}}")
            events.append(f"Dialogue: -1,{stamp(a+seconds)},{stamp(min(a+length,a+(i+1)/15))},Default,,0,0,0,,{tags}{word}\n")
    return events


def merge_titles(ass_path, events):
    """Move isolated accent words into the depth layer. Preserve caption phrases."""
    def seconds(value):
        h,m,s = value.split(":")
        return int(h)*3600+int(m)*60+float(s)
    def fields(line):
        parts = line.split(",",9)
        return seconds(parts[1]),seconds(parts[2]),re.sub(r"\{[^}]*\}","",parts[9]).strip().strip(".,!?").upper()
    spans = [fields(line) for line in events]
    keep = []
    for line in ass_path.read_text(encoding="utf8").splitlines(keepends=True):
        if line.startswith("Dialogue:"):
            a,b,text = fields(line)
            if any(text==word and a<end and b>begin for begin,end,word in spans):
                continue
        keep.append(line)
    ass_path.write_text("".join(keep+events),encoding="utf8")
