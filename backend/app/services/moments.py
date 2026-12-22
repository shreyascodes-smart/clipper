"""Local multilingual sentence embeddings. Never send transcript text to a provider."""
import logging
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


def rerank(candidates, sentences, focus):
    if not candidates:
        return
    anchors = ["What if everything you believe is wrong?", "I never told anyone this secret.",
               "This was the hardest moment of my life.", "I was terrified of failing.",
               "That is the lesson I learned.", "Here is how I solved the problem.",
               "Thanks for watching, subscribe and follow our sponsor.", focus or "key insight"]
    try:
        refs = encode(tuple(anchors))
        texts = [s["text"] for s in sentences]
        vectors = np.vstack([encode(tuple(texts[i:i+16])) for i in range(0,len(texts),16)])
        similarities = np.clip(vectors @ refs.T, 0, 1)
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
        closure = .4*f["ending"] + .3*f["payoff"] + .3*lesson
        relevance = .65*window[:,7].max() + .35*window[:,7].mean()
        emphasis = window[:,7] if focus else window[:,2:6].max(axis=1)
        c["topic"] = sentences[i+int(emphasis.argmax())]["text"][:180]
        editorial = (.55*c["score"] + 10*hook + 9*emotion + 18*closure +
                     8*continuity - 32*max(0,window[:,6].max()-.4))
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
