"""Local multilingual sentence embeddings. Never send transcript text to a provider."""
import logging
import re
from functools import lru_cache
import numpy as np

MODEL = "Xenova/paraphrase-multilingual-MiniLM-L12-v2"


@lru_cache(maxsize=1)
def encoder():
    import onnxruntime as ort
    from huggingface_hub import hf_hub_download
    from tokenizers import Tokenizer
    def cached(name):
        return hf_hub_download(MODEL, name, local_files_only=True)
    tokenizer = Tokenizer.from_file(cached("tokenizer.json"))
    tokenizer.enable_padding()
    tokenizer.enable_truncation(max_length=128)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    session = ort.InferenceSession(cached("onnx/model_quantized.onnx"), opts,
                                   providers=["CPUExecutionProvider"])
    return tokenizer, session


@lru_cache(maxsize=4096)
def encode(texts):
    tokenizer, session = encoder()
    batch = tokenizer.encode_batch(list(texts))
    ids = np.asarray([x.ids for x in batch], dtype=np.int64)
    mask = np.asarray([x.attention_mask for x in batch], dtype=np.int64)
    inputs = dict(input_ids=ids, attention_mask=mask, token_type_ids=np.zeros_like(ids))
    hidden = session.run(None, {x.name: inputs[x.name] for x in session.get_inputs()})[0]
    pooled = (hidden * mask[..., None]).sum(axis=1)
    return pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-8)


def takeaway(passage, preferred):
    """Return only verbatim, self-contained clauses. Silence is better than filler."""
    choices = []
    for part in re.split(r"(?<=[.!?।])\s+|,\s+|(?<=\w) (?=[A-Z][a-z]+ )",passage):
        # Respect unpunctuated transcript boundaries, including repeated restarts.
        match = re.search(r"\b(?:you (?:have to|must|need to|can only)|never|don't|stop|always)\b",part,re.I)
        if match and match.start()>18 and not re.search(r"\b(if|unless|not|think|said)\b",part[:match.start()],re.I):
            part = part[match.start():]
        words = re.findall(r"[\w'-]+",part.casefold())
        if not 4<=len(words)<=15 or len(set(words))/len(words)<.72 or part.endswith("?"):
            continue
        if re.search(r"^(?:yes|yeah|like|um|uh|and|but|or|so|because|gotta|yep|it would)\b|\b(?:the|and|or|if|to|with|a|that|is)$",part,re.I):
            continue
        lesson = bool(re.search(r"\b(?:you (?:have to|must|need to|can|become)|discipline|never|learn|stop|without|dream|success|don't|always|must|सीख|मेहनत|कभी)\b",part,re.I))
        if lesson or (part==preferred and part.endswith((".","!","।"))):
            choices.append((4*lesson+2*(part==preferred)+int(part.endswith((".","!","।"))),part))
    return max(choices,key=lambda x:x[0])[1] if choices else ""


def conversation_context(vectors):
    """Center on the complete conversation and compare adjacent topic windows.

    Prefix sums keep the work linear even on multi-hour interviews. The
    strength at k represents a possible chapter break before sentence k.
    """
    centered=vectors-vectors.mean(axis=0)
    prefix=np.vstack([np.zeros_like(centered[0]),np.cumsum(centered,axis=0)])
    at=np.arange(len(vectors))
    left=prefix[at]-prefix[np.maximum(0,at-5)]
    right=prefix[np.minimum(len(vectors),at+5)]-prefix[at]
    norm=np.linalg.norm(left,axis=1)*np.linalg.norm(right,axis=1)
    similarity=np.sum(left*right,axis=1)/np.maximum(norm,1e-8)
    breaks=np.zeros(len(vectors))
    if len(vectors)>=14:
        cutoff=min(.65,max(.05,float(np.quantile(-similarity[4:-4],.85))))
        breaks[4:-4]=np.clip((-similarity[4:-4]-cutoff)*3,0,1)
    return breaks


def rerank(candidates, sentences, focus):
    if not candidates:
        return
    anchors = ["What if everything you believe is wrong?", "I never told anyone this secret.",
               "This was the hardest moment of my life.", "I was terrified of failing.",
               "That is the lesson I learned.", "Here is how I solved the problem.",
               "Thanks for watching, subscribe and follow our sponsor.", focus or "key insight",
               "The surprising truth was the opposite of what I expected.",
               "That experience changed how I live and what I believe.",
               "Yeah, okay, that's right, I mean, you know what I mean."]
    try:
        refs = encode(tuple(anchors))
        texts = [s["text"] for s in sentences]
        vectors = np.vstack([encode(tuple(texts[i:i+16])) for i in range(0,len(texts),16)])
        similarities = np.clip(vectors @ refs.T, 0, 1)
        breaks=conversation_context(vectors)
    except Exception:
        logging.getLogger(__name__).warning("Context model unavailable", exc_info=True)
        for c in candidates:
            c["explanation"] += " · Rules only (model unavailable)"
        return
    for c in candidates:
        i, j = c["source_sentence_index"], c["last_sentence"]
        window = similarities[i:j+1]
        hook = max(window[0,:3])
        emotion = window[:,2:4].max()
        lesson = window[-2:,4:6].max()
        continuity = max(0, float(vectors[i] @ vectors[j])) if i != j else .5
        f = c["factor_scores"]
        if j>=i+2:
            body=vectors[i+1:j].mean(axis=0)
            body=body/max(float(np.linalg.norm(body)),1e-8)
            drift=float(body @ vectors[i])-max(float(body @ vectors[j]),float(vectors[i] @ vectors[j]))
            f["Topic drift"]=round(100*min(1,max(0,drift)))
        closure = .4*f["ending"] + .3*f["payoff"] + .3*lesson
        relevance = .65*window[:,7].max() + .35*window[:,7].mean()
        emphasis = window[:,7] if focus else window[:,2:6].max(axis=1)
        eligible = range(i+int(c.get("exchange",False)),j+1)
        if c.get("exchange"):
            related = vectors[i+1:j+1] @ vectors[i]
            f["Answer relevance"] = round(100*max(0,float(.7*related.max()+.3*related[-1])))
        # Prefer a complete, quotable line within the actual answer.
        lines = [k for k in eligible if 4<=sentences[k]["word_count"]<=15
                 and sentences[k]["text"].endswith((".","!","।"))
                 and sentences[k]["end"]<=c["end_time"]+.001]
        best = max(lines or eligible, key=lambda k: emphasis[k-i]+.2*window[k-i,4:6].max())
        if lines:
            headline=max(lines,key=lambda k: float(emphasis[k-i])+
                .45*float(window[k-i,[4,5,8,9]].max())-.6*float(window[k-i,10])-
                .025*abs(8-sentences[k]["word_count"]))
            c["_headline"]=sentences[headline]["text"]
        c["topic"] = sentences[best]["text"][:180]
        if c.get("exchange"):
            c["topic"] = takeaway(c["transcript_excerpt"][len(c["hook"]):].strip(),c["topic"])
        # Score the last idea separately from the strongest line anywhere in
        # the passage. Don't reward dragging a good answer into a new topic.
        payoff = float(window[-1,[4,5,8,9]].max())
        trailing = max(0,float(window[:,[4,5,8,9]].max())-payoff-.14)
        filler = max(0,float(max(window[0,10],window[-1,10]))-.35)
        f["Closing relevance"] = round(100*payoff)
        editorial = (.51*c["score"] + 9*hook + 8*emotion + 14*closure +
                     8*continuity + 10*payoff - 15*trailing - 26*filler -
                     32*max(0,window[:,6].max()-.4))
        # Keep the question with its answer even if the voices use different vocabulary.
        inside=breaks[i+1+int(c.get("exchange",False)):j+1]
        drift=float(inside.max()) if inside.size else 0
        f["Topic continuity"]=round(100*(1-drift))
        editorial+=3*float(breaks[i])-10*drift
        if j+1<len(breaks) and breaks[j+1]>.45:
            editorial+=4
            c["explanation"]+=" · before topic change"
        if c.get("exchange"):
            editorial += min(5,f["Answer relevance"]/10) - 9*(f["Answer relevance"]<18)
        if focus:
            editorial = .55*editorial + 45*min(1,relevance*1.6)
            f["Topic match"] = round(float(relevance)*100)
        f.update({"Retention estimate":round(40*f["pacing"]+30*float(hook)+30*float(closure)),
                  "Shareability estimate":round(50*float(emotion)+50*float(closure)),
                  "Hook":round(float(hook)*100), "Emotion":round(float(emotion)*100),
                  "Closure":round(float(closure)*100), "Continuity":round(continuity*100)})
        c["score"] = round(float(np.clip(editorial,0,100)),1)
        c["explanation"] += " · Local AI"
        if focus:
            c["explanation"] += " · " + focus
            if relevance < .22:
                c["explanation"] += " (weak match)"
        c["_vector"] = vectors[i:j+1].mean(axis=0)
        c["_ending"] = vectors[j]
