"""Sparse source-frame portrait masks and speech-timed camera moves."""
import logging
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from threading import Lock

import cv2
import numpy as np


def clean_token(raw):
    # Keep combining marks with their base characters across writing systems.
    return "".join(ch for ch in unicodedata.normalize("NFC",raw)
                   if ch.isalnum() or unicodedata.category(ch).startswith("M") or ch in "%'-").strip("-'")


def accents(segments, start, duration, emphasis, custom=""):
    """Select distinct words, honoring a manually chosen transcript word."""
    preferred = {clean_token(w).casefold() for w in emphasis.split()}
    target = clean_token(custom).casefold()
    choices = []
    stop = set("""absolutely extremely consistently everywhere literally probably basically
        sometimes obviously definitely exactly because would could should their about these
        those there's before thing things really going something where which what there
        they're being that's you're having every still actually people think gotta don't gonna
        whatever without myself understand another anything everything somebody everyone
        through always first doing guess question right maybe called course remember around
        during person saying getting again different started little today minutes seconds years
        pretty talking happened somehow yourself मतलब लेकिन क्योंकि""".split())
    stop.update("""the and for not with from that this your have just will what here they when
        then more into some were much also like than them want very know make been such well
        about only does good even really said next most yourself better honestly yeah going
        है हैं और तो क्या नहीं करना करता बहुत था एक आपको आपके में लिए साथ""".split())
    words=[(w,clean_token(w["word"])) for seg in segments or [] for w in seg.get("words",[])
           if start<=w["start"]<start+duration]
    counts=Counter(text.casefold() for _,text in words)
    for i,(word,text) in enumerate(words):
        token=text.casefold()
        at=word["start"]-start
        if at>=duration-.65 or not any(ch.isalnum() for ch in text) or len(text)>16:
            continue
        number=any(ch.isdigit() for ch in text)
        if target:
            if token!=target:
                continue
        elif token in stop or (len(text)<(4 if text.isascii() else 2) and not number and token not in preferred):
            continue
        # Rank by the current passage, not a dictionary of favored topics.
        following=words[i+1][0]["start"] if i+1<len(words) else start+duration
        pause=max(0,following-word["end"])
        boundary=bool(re.search(r"[.!?।,;:]\s*$",word["word"]))
        score=(12*(token in preferred)+min(7,len(text))*.55+min(3,4*(word["end"]-word["start"]))
               +2*number+2*boundary+min(2,pause*4)+min(2,counts[token]-1))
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


def placement(masks, word, face, inset, aspect=9/16):
    """Search the visible picture for one stable, readable title across the cue."""
    from PIL import Image, ImageDraw
    from .editorial import typeface
    font,metric=typeface(face)
    if metric is None or not masks or not word:
        return None
    left,top,right,bottom=metric.getbbox(word)
    if right<=left or bottom<=top:
        return None
    raster=Image.new("L",(right-left,bottom-top))
    ImageDraw.Draw(raster).text((-left,-top),word,font=metric,fill=255)
    line=sum(metric.getmetrics())
    # The ASS canvas uses 1080x1920 for every export, but glyphs scale by video
    # height. Compute size in picture space, and position in script space.
    rows,cols=masks[0].shape
    subjects=np.stack([cv2.dilate((m>.34).astype("uint8"),np.ones((3,3),np.uint8)) for m in masks])
    union=subjects.max(axis=0)
    # Inset bounds follow the rounded window in editorial.compose. Keep clear
    # of regular captions in the middle of the picture.
    pad=round(cols*(.08 if inset else .055))
    y0=round(rows*(.304 if inset else .065))
    y1=round(rows*(.464 if inset else .405))
    usable=cols-2*pad
    ratio=aspect*rows/cols
    preferred=min(y1-y0,round(rows*(.15 if inset else .19)))
    best=None
    # Search from headline scale down to the smallest legible type. At each
    # height find open horizontal runs, including gaps between multiple people.
    for width in np.linspace(usable,usable*.28,10):
        sy=min(preferred/(bottom-top),width*ratio/(right-left)*1.85)
        sx=min(width/(right-left),sy*1.12/ratio)
        w,h=round((right-left)*sx),round((bottom-top)*sy)
        if h<rows*.043 or w<max(cols*.18,len(word)*5):
            continue
        ink=cv2.resize(np.asarray(raster),(w,h),interpolation=cv2.INTER_AREA)>64
        if not ink.any():
            continue
        # Overlapping windows catch narrow letters on either side of a boundary.
        step=max(4,round(w/len(word)))
        starts=np.arange(0,w-step+1,max(1,step//2))
        starts=np.unique(np.append(starts,w-step))
        counts=np.cumsum(np.r_[0,ink.sum(axis=0)])
        totals=np.maximum(1,counts[starts+step]-counts[starts])
        for y in range(y0,y1-h+1,max(1,rows//70)):
            blocked=union[y:y+h].sum(axis=0)
            # Prefix sums cheaply identify the least obstructed positions.
            sums=np.cumsum(np.r_[0,blocked])
            occupied=sums[w:]-sums[:-w]
            positions=np.arange(pad,cols-pad-w+1)
            distance=np.abs(positions+w/2-cols/2)/cols
            cost=occupied[positions]/(w*h)+.05*distance
            candidates={int(positions[cost.argmin()]),(cols-w)//2}
            for x in sorted(candidates):
                covered=(subjects[:,y:y+h,x:x+w]*ink).sum(axis=1)
                loss=covered.sum(axis=1)/ink.sum()
                if loss.max()>.22:
                    continue
                prefix=np.pad(covered.cumsum(axis=1),((0,0),(1,0)))
                worst=((prefix[:,starts+step]-prefix[:,starts])/totals).max()
                off_center=abs(x+w/2-cols/2)/cols
                if worst>(.42 if off_center<.1 else .22):
                    continue
                score=w*h*(1-loss.mean()-.18*off_center-.06*(y-y0)/(y1-y0))
                if best is None or score>best[0]:
                    cx=round((x+w/2)*1080/cols)
                    cy=round((y+(line/2-top)*sy)*1920/rows)
                    best=(score,(font,cx,cy,round(line*sy*1920/rows),round(100*sx*ratio/sy)))
    return best[1] if best else None


def cue_masks(session, source, start, a, length, vf, fps, ffmpeg, run, cancelled, inset, aspect):
    """Run portrait inference at the picture aspect, then map back into ASS space."""
    timed=vf.replace("on/",f"(on+{a*fps:.4f})/")
    # Use even decode sizes and MODNet input sizes divisible by 32.
    width=round(448*min(1,aspect)/2)*2
    height=round(448*min(1,1/aspect)/2)*2
    filters=f"setpts=PTS-STARTPTS+{a:.4f}/TB,{timed},setpts=PTS-STARTPTS,fps=15,scale={width}:{height}"
    result=run([ffmpeg,"-v","error","-ss",str(start+a),"-t",str(length),"-i",str(source),
                "-an","-vf",filters,"-pix_fmt","rgb24","-f","rawvideo","-"],binary=True)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace")[-600:])
    frames=np.frombuffer(result.stdout,np.uint8).reshape(-1,height,width,3)
    if len(frames)<int(length*15)-1:
        return []
    band=min(height,round(width*.844)) if inset else height
    top=(height-band)//2
    dims=tuple(max(32,round(v*14/max(width,band))*32) for v in (width,band))
    masks=[]
    for frame in frames:
        if cancelled and cancelled():
            raise InterruptedError("Render cancelled")
        picture=cv2.resize(frame[top:top+band],dims)
        x=picture.astype(np.float32).transpose(2,0,1)[None]/127.5-1
        mask=session.run(None,{session.get_inputs()[0].name:x})[0].squeeze()
        if mask.ndim!=2 or not np.isfinite(mask).all() or not .025<(mask>.34).mean()<.88:
            return []
        mapped=np.zeros((height,width),np.float32)
        mapped[top:top+band]=cv2.resize(mask,(width,band))
        masks.append(cv2.resize(mapped,(256,448)))
    return masks


def titles(source, start, duration, cues, style, vf, fps, ffmpeg, run, stamp, cancelled, inset=False, face="book", sparse=False, aspect=9/16):
    if not cues or style not in ("serif","bold","outline"):
        return []
    try:
        session=model()
    except Exception:
        logging.getLogger(__name__).warning("Portrait model unavailable. Using readable fallback.")
        session=None
    events=[]
    for t,word in cues:
        if cancelled and cancelled():
            raise InterruptedError("Render cancelled")
        a=max(0,t-.15)
        length=min(1.55,duration-a)
        key=face if style=="serif" else "condensed"
        if re.search("[\u0900-\u097f]",word):
            key="hindi"
        word=word.upper()
        fit=None
        if session is not None:
            try:
                masks=cue_masks(session,source,start,a,length,vf,fps,ffmpeg,run,cancelled,inset,aspect)
                paths=[silhouette(mask) for mask in masks]
                if paths and all(paths):
                    fit=placement(masks,word,key,inset,aspect)
            except InterruptedError:
                raise
            except Exception:
                logging.getLogger(__name__).warning("Depth unavailable at %.2fs, using captions",a,exc_info=True)
        if not fit:
            # Other layouts already have foreground captions. Behind-only
            # needs its own readable line when the speaker fills the frame.
            if sparse:
                from .editorial import typeface
                font,metric=typeface("hindi" if key=="hindi" else "condensed")
                units=metric.getlength(word)/sum(metric.getmetrics()) if metric else len(word)
                size=max(1,min(146,int(1920*aspect*.78/max(1,units))))
                tags=rf"{{\an5\q2\pos(540,{1220 if inset else 1390})\fn{font}\fs{size}\b0\bord4\3c&H101010&\c&HFFFFFF&\fad(85,110)}}"
                events.append(f"Dialogue: 2,{stamp(a)},{stamp(a+length)},Default,,0,0,0,,{tags}{word}\n")
            continue
        font,x,y,size,scale=fit
        ink=(r"\1a&HFF&\3c&HF8F8FF&\bord4" if style=="outline" else
             r"\1c&HF7FAFF&\3c&H101010&\bord2")
        for i,path in enumerate(paths):
            seconds = i/15
            fade = max(0,min(1,(seconds+.04)/.14,(length-seconds)/.16))
            alpha = round(255*(1-fade))
            tags = (rf"{{\an5\q2\pos({x},{y})\fn{font}\fs{size}\fscx{scale}\b0\i0\shad2\4c&H101010&\alpha&H{alpha:02X}&"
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
