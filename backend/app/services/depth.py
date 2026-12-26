"""Sparse source-frame portrait masks and speech-timed camera moves."""
import logging
import re
from functools import lru_cache
from threading import Lock

import cv2
import numpy as np


def accents(segments, start, duration, emphasis, custom=""):
    """Select distinct words, honoring a manually chosen transcript word."""
    preferred = set(re.findall(r"\w+", emphasis.casefold()))
    target = custom.strip().casefold()
    choices = []
    stop = set("absolutely extremely consistently everywhere literally probably basically sometimes obviously definitely exactly because would could should their about these those there's before thing things really going something where which what there they're being that's you're having every still actually people think gotta don't gonna".split())
    for seg in segments or []:
        for word in seg.get("words",[]):
            text = re.sub(r"[^\w%'-]", "", word["word"]).strip("-'")
            token = text.casefold()
            at = word["start"]-start
            if not 0<=at<duration-.65 or not text or len(text)>16:
                continue
            if target:
                if token!=target:
                    continue
            elif len(text)<5 or token in stop:
                continue
            score = (9*(token in preferred)+min(8,len(text))+5*(token in {"mind","focus","present","attention","discipline","learn","losing","winning","failure","fear","motivation","motivated","dopamine","brain","stress","memory","action","sleep","control"})+
                     min(3,4*(word["end"]-word["start"]))+2*bool(re.search(r"\d",text)))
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


def titles(source, start, duration, cues, style, vf, fps, ffmpeg, run, stamp, cancelled, inset=False, face="book"):
    if not cues or style not in ("serif","bold","outline"):
        return []
    try:
        session = model()
    except Exception:
        logging.getLogger(__name__).warning("Portrait model unavailable. Keeping normal captions.")
        return []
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
        from .editorial import typeface
        font = typeface(face)[0] if style=="serif" else "Gill Sans MT"
        if re.search("[\u0900-\u097f]",word):
            font = "Nirmala UI"
        word = word.upper()
        units = sum(.36 if ch in "I1" else 1 if ch in "MW" else .76 for ch in word)
        size = min(248,int((1030 if style=="serif" else 940)/max(1,units)))
        ink = (r"\1a&HFF&\3c&HECF8FF&\bord3" if style=="outline" else
               r"\c&H9FCBFF&\bord0" if style=="bold" else r"\c&HF1F5FF&\bord0")
        masks = []
        for frame in frames:
            if cancelled and cancelled():
                raise InterruptedError("Render cancelled")
            picture = frame[112:336] if inset else frame
            if inset:
                picture = cv2.resize(picture,(384,320))
            x = picture.astype(np.float32).transpose(2,0,1)[None]/127.5-1
            mask = session.run(None,{session.get_inputs()[0].name:x})[0].squeeze()
            masks.append(np.pad(cv2.resize(mask,(256,224)),((112,112),(0,0))) if inset else mask)
        paths = [silhouette(np.mean(masks[max(0,i-1):i+2],axis=0)) for i in range(len(masks))]
        good = [i for i,path in enumerate(paths) if path]
        if not good or len(good)<len(paths)*.75:
            continue
        for i,path in enumerate(paths):
            if not path:
                path = paths[min(good,key=lambda j:abs(j-i))]
            seconds = i/15
            fade = max(0,min(1,(seconds+.03)/.22,(length-seconds)/.25))
            y = 674+round(45*(1-min(1,seconds/.35))**3)
            alpha = round(255*(1-.95*fade))
            tags = (rf"{{\an5\pos(540,{y})\fn{font}\fs{size}\b{int(style=='bold')}\i0\shad0\alpha&H{alpha:02X}&"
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
