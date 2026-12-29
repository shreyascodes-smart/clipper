"""Shot-locked podcast framing. All times here are relative to the trim."""
from functools import lru_cache
import hashlib
from pathlib import Path
from urllib.request import urlopen

import cv2
import numpy as np

from app.core.config import get_settings


@lru_cache(maxsize=1)
def model():
    path = Path(get_settings().DATA_DIR) / "models/yunet.onnx"
    try:
        if path.exists():
            raw = path.read_bytes()
        else:
            with urlopen("https://media.githubusercontent.com/media/opencv/opencv_zoo/main/"
                         "models/face_detection_yunet/face_detection_yunet_2023mar.onnx", timeout=6) as response:
                raw = response.read(300000)
        if hashlib.sha256(raw).hexdigest() != "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4":
            return None
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        return str(path)
    except OSError:
        return None


def observe(frame, detector, cascade):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    if detector:
        boxes = detector.detect(frame)[1]
        if boxes is None:
            return []
    else:
        boxes = cascade.detectMultiScale(gray, 1.12, 5, minSize=(32,32))
    faces = []
    for box in sorted(boxes, key=lambda b: -float(b[2])*b[3])[:2]:
        x,y,w,h = box[:4]
        if faces and (w < faces[0][1]*.52 or abs((x+w/2)/frame.shape[1]-faces[0][0]) < .21):
            continue
        if detector:
            # Register on eyes and nose so nodding doesn't count as speech.
            transform = cv2.getAffineTransform(box[4:10].reshape(3,2),
                                               np.float32([[14,18],[34,18],[24,30]]))
            patch = cv2.warpAffine(gray,transform,(48,56))
        else:
            patch = cv2.resize(gray[y:y+h,x:x+w],(48,56))
        faces.append(((x+w/2)/frame.shape[1],w,patch))
    return sorted(faces,key=lambda f:f[0])


def frame_shot(rows, words, turns=(), previous=None):
    pairs = [(t,f) for t,f in rows if len(f)==2]
    if len(pairs)<max(3,len(rows)*.45):
        centers = [max(f,key=lambda item:item[1])[0] for _,f in rows if f]
        return [(rows[0][0],float(np.median(centers)) if centers else .5)]
    centers = np.median([[a[0],b[0]] for _,(a,b) in pairs],axis=0)
    movement = []
    for (t,prev),(u,now) in zip(pairs,pairs[1:]):
        if u-t>.4:
            continue
        scores = []
        for a,b in zip(prev,now):
            diff = cv2.absdiff(a[2],b[2])
            scores.append(np.clip(diff[33:48,11:37].mean()-.8*diff[10:26,10:38].mean(),0,24))
        movement.append(((u+t)/2,scores[1]-scores[0]))

    def activity(a,b):
        values = [v for t,v in movement if a<=t<b]
        # A single head turn or detector jump must not dominate an entire turn.
        if len(values)>=5:
            values=sorted(values)[1:-1]
        return np.mean(values) if values else 0

    begin, end = rows[0][0], rows[-1][0]
    # Calibrate anonymous voices to the two visible faces separately for
    # each camera angle. Only measure lips during the corresponding speech.
    spans = [(max(a,begin),min(b,end),label) for a,b,label in turns
             if min(b,end)-max(a,begin)>.45]
    if spans:
        evidence = [[],[]]
        for a,b,label in spans:
            evidence[label].append(activity(a,min(b,a+1.8)))
        if all(evidence) and abs(np.median(evidence[1])-np.median(evidence[0]))>=1:
            right_voice = int(np.median(evidence[1])>np.median(evidence[0]))
            cuts = []
            for a,b,label in spans:
                center = centers[int(label==right_voice)]
                if not cuts:
                    cuts.append((begin,center))
                elif center!=cuts[-1][1] and a-cuts[-1][0]>=.65:
                    # Brief acknowledgements often overlap the main speaker.
                    # Require matching mouth activity for those short turns.
                    if b-a<.85 and activity(a,b)*(1 if label==right_voice else -1)<1:
                        continue
                    cuts.append((a,center))
            return cuts
        if len(turns)==1:
            side=int(activity(spans[0][0],spans[0][1])>0)
            if previous is not None:
                # Same voice over a cut from a close-up to a shared angle.
                # Match the registered face patches rather than listener motion.
                def similarity(patch):
                    return float(cv2.matchTemplate(patch,previous,cv2.TM_CCOEFF_NORMED)[0,0])
                scores=[np.median([similarity(f[i][2]) for _,f in pairs[:12]]) for i in (0,1)]
                if max(scores)>.32 and abs(scores[0]-scores[1])>.035:
                    side=int(np.argmax(scores))
            return [(begin,centers[side])]
    handoffs = [b["start"] for a,b in zip(words,words[1:])
                if a["word"].strip().endswith(("?","？")) and begin+.7<b["start"]<end-.4]
    first_end = min(handoffs or [begin+1.7])
    # Compare activity across turns to cancel persistent movement from
    # one participant (for example a listener smiling or nodding).
    baseline = activity(first_end,first_end+1.8) if handoffs else 0
    first_activity=activity(begin,first_end)
    side = int(first_activity>baseline if abs(first_activity-baseline)>=2 else first_activity>0)
    cuts = [(begin,centers[side])]
    for t in handoffs:
        if t-cuts[-1][0]<.8:
            continue
        reply = activity(t,t+1.8)-activity(max(begin,t-2),t)
        # A question mark alone is not a speaker change. Hold on rhetorical
        # questions and listener reactions until the opposite face speaks.
        if abs(reply)>=2 and int(reply>0)!=side and activity(t,t+1.8)*(1-2*side)>0:
            side = 1-side
            cuts.append((t,centers[side]))
    if not handoffs:
        # Require sustained evidence before switching on unpunctuated dialogue.
        for w in words:
            t = w["start"]
            if cuts[-1][0]+1.5<t<end-.9 and all(
                    activity(a,a+.55)*(1-2*side)>2 for a in (t,t+.55)):
                side = 1-side
                cuts.append((t,centers[side]))
    return cuts


def speaker_filter(path,start,duration,segments,sw,sh,width,height,audio_path=None):
    cw = int(sh*width/height)//2*2
    words = [dict(w,start=max(0,w["start"]-start),end=min(duration,w["end"]-start))
             for s in segments or [] for w in s.get("words",[]) if w["end"]>start and w["start"]<start+duration]
    size = (480,round(480*sh/sw))
    detector = cv2.FaceDetectorYN.create(model(),"",size,.75) if model() else None
    cascade = None if detector else cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_frontalface_default.xml")
    cap = cv2.VideoCapture(str(path))
    rows,cuts = [],[]
    turns = previous = None
    def finish_shot():
        nonlocal turns,previous
        if turns is None and sum(len(f)==2 for _,f in rows)>=max(3,len(rows)*.45):
            from .dialogue import detect_turns
            turns = detect_turns(audio_path,start,words)
        cuts.extend(frame_shot(rows,words,turns or (),previous))
        singles=[f[0][2] for _,f in rows if len(f)==1]
        previous=np.median(singles[-8:],axis=0).astype("uint8") if len(singles)>=3 and len(singles)>.7*len(rows) else None
    last = None
    motion=0.
    try:
        rate = cap.get(cv2.CAP_PROP_FPS) or 30
        cap.set(cv2.CAP_PROP_POS_MSEC,start*1000)
        for i in range(round(duration*rate)):
            ok,frame = cap.read()
            if not ok:
                break
            thumb = cv2.resize(frame,(48,27),interpolation=cv2.INTER_AREA)
            if rows:
                # Black studio sets change only over face-sized regions at cuts.
                delta=cv2.absdiff(thumb,last).mean(axis=2)
                tiles=delta.reshape(9,3,12,4).mean(axis=(1,3)).ravel()
                peak=np.partition(tiles,-6)[-6:].mean()
                if delta.mean()>24 or (peak>max(32,motion*2.6) and delta.mean()>3):
                    finish_shot()
                    rows=[]
                motion=.75*motion+.25*min(peak,32)
            last = thumb
            t = i/rate
            if not rows or t-rows[-1][0]>=.14:
                faces=observe(cv2.resize(frame,size),detector,cascade)
                if rows and len(faces)==len(rows[-1][1])==1 and abs(faces[0][0]-rows[-1][1][0][0])>.18:
                    finish_shot()
                    rows=[]
                rows.append((t,faces))
    finally:
        cap.release()
    if rows:
        finish_shot()
    # Step function, never interpolate between faces or across camera edits.
    def offset(x):
        return str(max(0,min(sw-cw,round(sw*x-cw/2))))
    expr = offset(cuts[-1][1] if cuts else .5)
    for (_,x),(t,_) in reversed(list(zip(cuts,cuts[1:]))):
        expr = f"if(lt(t,{t-.0001:.5f}),{offset(x)},{expr})"
    return f"crop={cw}:{sh}:'{expr}':0,scale={width}:{height},setsar=1"
