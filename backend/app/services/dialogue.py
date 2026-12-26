"""Local waveform boundaries and anonymous, per-clip voice turns."""
from functools import lru_cache
import hashlib
import logging
from pathlib import Path
from urllib.request import urlopen
import wave

import numpy as np

from app.core.config import get_settings


def audio_samples(path):
    if not path or not Path(path).is_file():
        return None
    try:
        with Path(path).open("rb") as stream, wave.open(stream, "rb") as f:
            if (f.getframerate(), f.getsampwidth(), f.getnchannels()) != (16000, 2, 1):
                return None
            offset = stream.tell()
            return np.memmap(path, mode="r", dtype="<i2", offset=offset, shape=(f.getnframes(),))
    except (OSError, ValueError, wave.Error, EOFError):
        return None


def landing(samples, end, following):
    """Look past the ASR timestamp for a quiet run without crossing the next word."""
    limit = min(end+.62, following)
    if samples is not None:
        limit = min(limit, len(samples)/16000)
    room = max(0, limit-end)
    if samples is None or room < .06:
        return end+min(.24, room*.65), False
    i = round(end*16000)
    before = samples[max(0,i-11200):i].astype("f")
    tail = samples[i:round(limit*16000)].astype("f")
    if not before.size or len(tail)<800:
        return end, False
    rms = np.sqrt((tail[:len(tail)//160*160].reshape(-1,160)**2).mean(axis=1))
    threshold = max(40, np.sqrt(np.mean(before**2))*.15)
    quiet = rms < threshold
    # Require at least 60ms of quiet, then leave a short breath at the end.
    for k in range(len(rms)-5):
        if quiet[k:k+6].all():
            stop = k+6
            while stop<len(rms) and quiet[stop] and stop<k+24:
                stop += 1
            return end+(stop-1)*.01, True
    return end+min(.25,room*.75), False


@lru_cache(maxsize=1)
def voice_model():
    """WeSpeaker VoxCeleb ResNet34 LM, ONNX Community quantization (CC BY 4.0)."""
    import onnxruntime as ort
    path = Path(get_settings().DATA_DIR)/"models/voice.onnx"
    if path.exists():
        raw = path.read_bytes()
    else:
        with urlopen("https://huggingface.co/onnx-community/wespeaker-voxceleb-resnet34-LM/"
                     "resolve/main/onnx/model_quantized.onnx",timeout=8) as response:
            raw = response.read(6700000)
    if hashlib.sha256(raw).hexdigest() != "f73f647730ae440ae411c2241290f42ff5b2106dd3176c897fe6fbb1950d5393":
        raise ValueError("Unexpected speaker model digest")
    if not path.exists():
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(raw)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    return ort.InferenceSession(raw,opts,providers=["CPUExecutionProvider"])


@lru_cache(maxsize=1)
def filters():
    mel = 1127*np.log1p(np.arange(257)*16000/512/700)
    edges = np.linspace(1127*np.log1p(20/700),mel[-1],82)
    return np.maximum(0,1-abs(mel[:,None]-edges[1:-1])/(edges[1]-edges[0])).astype("f")


def embedding(samples):
    frames = np.lib.stride_tricks.sliding_window_view(samples,400)[::160].astype("f")
    frames -= frames.mean(axis=1,keepdims=True)
    frames[:,1:] -= .97*frames[:,:-1]
    frames[:,0] *= .03
    power = abs(np.fft.rfft(frames*np.hamming(400),512))**2
    feat = np.log(np.maximum(1e-7,power @ filters())).astype("f")
    feat -= feat.mean(axis=0)
    vec = voice_model().run(None,{"input_features":feat[None]})[0][0]
    return vec/max(1e-7,np.linalg.norm(vec))


def verify_exchanges(candidates,sentences,samples,limit):
    """Check each shortlisted question once, regardless of alternate endings."""
    if samples is None:
        return
    verified = {}
    for c in sorted(candidates,key=lambda item:-item["score"]):
        if not c.get("exchange"):
            continue
        i = c["source_sentence_index"]
        if i not in verified:
            if len(verified)>=limit:
                continue
            question = sentences[i]
            end = question["end"]
            start = sentences[i+1]["start"]
            q = samples[round(max(question["start"],end-2.5)*16000):round(end*16000)]
            a = samples[round(start*16000):round(min(start+2.5,c["end_time"])*16000)]
            if min(len(q),len(a))<14400 or min(np.std(q),np.std(a))<45:
                continue
            try:
                verified[i] = float(embedding(q)@embedding(a))
            except Exception:
                logging.getLogger(__name__).warning("Skipping voice verification",exc_info=True)
                return
        similarity = verified[i]
        if similarity>.35:
            c["exchange"] = False
            c["score"] = max(0,c["score"]-6)
        elif similarity<.16:
            c["explanation"] += " · distinct voices"
            c["score"] = min(100,c["score"]+4)


def voice_turns(samples, start, words):
    """Cluster short speech spans within one clip. Never persist voice vectors."""
    if samples is None or not words:
        return []
    chunks = []
    a = words[0]["start"]
    for i,w in enumerate(words):
        b = w["end"]
        following = words[i+1]["start"] if i+1<len(words) else None
        if following is None or b-a>=2.3 or (b-a>=.85 and (
                following-b>.32 or w["word"].strip().endswith((".","?","!","।","？")))):
            segment = samples[round((start+a)*16000):round((start+b)*16000)]
            if len(segment)>=13600 and np.std(segment)>45:
                chunks.append((a,b,embedding(segment)))
            a = following
    if len(chunks)<2:
        return []
    vectors = np.stack([c[2] for c in chunks])
    sim = vectors@vectors.T
    # Two-person shots only. Seed with the least similar pair, then average
    # each speaker's windows to reduce sensitivity to short interjections.
    left,right = np.unravel_index(sim.argmin(),sim.shape)
    single = [(chunks[0][0],chunks[-1][1],0)]
    if sim[left,right]>.32:
        return single
    seeds = vectors[[left,right]]
    for _ in range(2):
        labels = (vectors@seeds.T).argmax(axis=1)
        if len(set(labels))<2:
            return []
        seeds = np.stack([vectors[labels==side].mean(axis=0) for side in (0,1)])
        seeds /= np.maximum(1e-7,np.linalg.norm(seeds,axis=1,keepdims=True))
    if seeds[0]@seeds[1]>.29:
        return single
    margins = vectors@(seeds[1]-seeds[0])
    turns = []
    for i,(a,b,_) in enumerate(chunks):
        if abs(margins[i])<.12:
            continue
        label = int(margins[i]>0)
        if turns and turns[-1][2]==label:
            turns[-1] = (turns[-1][0],b,label)
        else:
            turns.append((a,b,label))
    return turns


def detect_turns(path,start,words):
    try:
        return voice_turns(audio_samples(path),start,words)
    except Exception:
        logging.getLogger(__name__).warning("Voice analysis unavailable, using visual tracking",exc_info=True)
        return []
