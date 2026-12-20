"""Candidate moment segmentation + multi-factor viral scoring (local, heuristic)."""
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_WEIGHTS = {
    "energy": 6,
    "hook": 12,
    "emotion": 12,
    "curiosity": 12,
    "completeness": 15,
    "educational": 10,
    "payoff": 10,
    "engagement": 8,
    "visual": 7,
    "ending": 5,
    "pacing": 3,
}

QUESTION_STARTS = {"why", "how", "what", "who", "where", "when", "can", "could", "would", "should", "is", "are", "do", "does", "did", "will"}
HOOK_WORDS = {"look", "listen", "secret", "truth", "actually", "wait", "hold on", "stop", "imagine", "think about", "here is", "here's"}
EMOTION_WORDS = {"love", "hate", "amazing", "terrible", "worst", "best", "crazy", "insane", "shocking", "unbelievable", "heartbreaking", "hilarious", "devastating", "incredible", "disaster"}
CURIOSITY_WORDS = {"secret", "hidden", "never", "nobody", "no one", "why", "how", "what if", "imagine", "unlock", "reveal", "exposed"}
EDU_WORDS = {"because", "reason", "how to", "step", "first", "second", "third", "explanation", "study", "research", "fact", "data", "process"}
PAYOFF_WORDS = {"so", "therefore", "that's why", "in short", "bottom line", "ultimately", "conclusion", "that is why"}
ENGAGE_WORDS = {"you", "your", "we", "us", "let's", "together"}

def _sentences_from_words(words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Group Whisper words into sentence-like segments using punctuation/pauses."""
    if not words:
        return []
    sentences: List[Dict[str, Any]] = []
    cur: List[Dict[str, Any]] = []
    for w in words:
        if cur and w["start"]-cur[-1]["end"] > .75:
            sentences.append(_finalize(cur))
            cur = []
        cur.append(w)
        text = w.get("word", "")
        cut = text.rstrip().endswith((".", "!", "?", "…"))
        gap = w.get("start", 0) - (cur[0].get("start", 0) if cur else 0)
        if cut or text.rstrip().endswith("।") or gap > 9.0:
            sentences.append(_finalize(cur))
            cur = []
    if cur:
        sentences.append(_finalize(cur))
    return sentences


def _finalize(words: List[Dict[str, Any]]) -> Dict[str, Any]:
    text = " ".join(w.get("word", "").strip() for w in words).strip()
    return {
        "start": words[0].get("start", 0),
        "end": words[-1].get("end", 0),
        "text": text,
        "words": words,
        "word_count": len(words),
    }


def _expand_context(sentences: List[Dict[str, Any]], idx: int, min_dur: float, max_dur: float) -> Tuple[float, float]:
    """Grow a window around sentence idx to capture context (lead-in + payoff)."""
    start = sentences[idx]["start"]
    end = sentences[idx]["end"]
    if idx > 0 and start-sentences[idx-1]["end"]<=2.5 and (end - sentences[idx - 1]["start"]) <= max_dur:
        prev_start = sentences[idx - 1]["start"]
        if end - prev_start <= max_dur:
            start = prev_start
    if idx + 1 < len(sentences) and sentences[idx+1]["start"]-end<=2.5 and (sentences[idx + 1]["end"] - start) <= max_dur:
        end = sentences[idx + 1]["end"]
    for following in range(idx+1, len(sentences)):
        if end-start >= min_dur:
            break
        sentence = sentences[following]
        if sentence["start"]-end>2.5 or sentence["end"]-start>max_dur:
            break
        end = sentence["end"]
    return start, end


@dataclass
class FactorScores:
    energy: float = 0.0
    hook: float = 0.0
    emotion: float = 0.0
    curiosity: float = 0.0
    completeness: float = 0.0
    educational: float = 0.0
    payoff: float = 0.0
    engagement: float = 0.0
    visual: float = 0.0
    ending: float = 0.0
    pacing: float = 0.0

    def total(self, weights: Dict[str, int]) -> float:
        return sum(
            getattr(self, k) * weights.get(k, 0) / 100.0
            for k in DEFAULT_WEIGHTS
        )


def _text_features(text: str) -> Dict[str, float]:
    low = text.lower()
    return {
        "starts_question": any(low.startswith(q + " ") or low == q for q in QUESTION_STARTS),
        "has_hook": any(h in low for h in HOOK_WORDS),
        "has_emotion": any(e in low for e in EMOTION_WORDS),
        "has_curiosity": any(c in low for c in CURIOSITY_WORDS),
        "has_edu": any(e in low for e in EDU_WORDS),
        "has_payoff": any(p in low for p in PAYOFF_WORDS),
        "has_engage": any(e in low for e in ENGAGE_WORDS),
        "has_question_mark": "?" in text,
        "has_exclamation": "!" in text,
        "caps_ratio": sum(1 for c in text if c.isupper()) / max(len(text), 1),
        "starts_capital": text[:1].isupper() if text else False,
        "ends_punct": text.rstrip()[-1:] in (".", "!", "?", "…") if text else False,
    }


def score_candidate(sentences: List[Dict[str, Any]], idx: int, start: float, end: float, weights: Dict[str, int], scene_times: Optional[List[float]] = None) -> Tuple[float, FactorScores]:
    text = sentences[idx]["text"]
    feats = _text_features(text)
    f = FactorScores()

    sample = sentences[idx]["words"]
    f.energy = min(1.0, sum(w.get("energy",0) for w in sample)/max(1,len(sample)) * 6)
    f.hook = 1.0 if feats["starts_question"] or feats["has_hook"] else 0.5 if feats["starts_capital"] else 0.2
    emo = int(feats["has_emotion"]) + int(feats["has_exclamation"])
    f.emotion = min(1.0, 0.4 * emo + feats["caps_ratio"])
    f.curiosity = 0.8 if feats["has_question_mark"] else 0.0
    f.curiosity += 0.6 if feats["has_curiosity"] else 0.0
    f.curiosity = min(1.0, f.curiosity)
    f.completeness = 0.6 if feats["starts_capital"] else 0.2
    f.completeness += 0.4 if feats["ends_punct"] else 0.0
    f.educational = 0.8 if feats["has_edu"] else 0.3 if feats["starts_question"] else 0.1
    f.payoff = 0.7 if feats["has_payoff"] else 0.3
    if idx + 1 < len(sentences) and feats["has_payoff"]:
        f.payoff = min(1.0, f.payoff + 0.2)
    f.engagement = 0.8 if feats["has_engage"] else 0.3
    f.visual = 0.5
    if scene_times:
        for st in scene_times:
            if start - 2.0 <= st <= end + 2.0:
                f.visual = 1.0
                break
    f.ending = 0.9 if feats["ends_punct"] else 0.4
    dur = end - start
    if 15.0 <= dur <= 60.0:
        f.pacing = 1.0 if 20.0 <= dur <= 50.0 else 0.7
    else:
        f.pacing = 0.3

    return round(f.total(weights) * 100, 1), f


def _jaccard(a: str, b: str) -> float:
    sa = set(re.findall(r"\w+", a.lower()))
    sb = set(re.findall(r"\w+", b.lower()))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def generate_candidates(
    words: List[Dict[str, Any]],
    scene_times: Optional[List[float]] = None,
    min_duration: float = 15.0,
    max_duration: float = 60.0,
    min_score: float = 50.0,
    max_candidates: int = 10,
    weights: Optional[Dict[str, int]] = None,
) -> List[Dict[str, Any]]:
    weights = weights or DEFAULT_WEIGHTS
    sentences = _sentences_from_words(words)
    if not sentences:
        return []

    cands: List[Dict[str, Any]] = []
    for idx, sent in enumerate(sentences):
        start, end = _expand_context(sentences, idx, min_duration, max_duration)
        dur = end - start
        if dur < min_duration or dur > max_duration:
            continue
        score, factors = score_candidate(sentences, idx, start, end, weights, scene_times)
        if score < min_score:
            continue
        cands.append({
            "start_time": round(start, 3),
            "end_time": round(end, 3),
            "duration": round(dur, 3),
            "score": score,
            "title": sent["text"][:60],
            "hook": "",
            "explanation": "Strongest signals: " + ", ".join(sorted(vars(factors), key=vars(factors).get, reverse=True)[:3]),
            "transcript_excerpt": sent["text"],
            "factor_scores": {
                "energy": factors.energy, "hook": factors.hook, "emotion": factors.emotion, "curiosity": factors.curiosity,
                "completeness": factors.completeness, "educational": factors.educational,
                "payoff": factors.payoff, "engagement": factors.engagement,
                "visual": factors.visual, "ending": factors.ending, "pacing": factors.pacing,
            },
            "source_sentence_index": idx,
        })

    cands.sort(key=lambda c: -c["score"])
    selected: List[Dict[str, Any]] = []
    for c in cands:
        overlap = False
        for s in selected:
            if _overlaps(c, s) or _jaccard(c["transcript_excerpt"], s["transcript_excerpt"]) > 0.55:
                overlap = True
                break
        if not overlap:
            selected.append(c)
        if len(selected) >= max_candidates:
            break

    for i, c in enumerate(selected):
        c["rank"] = i + 1
        c["overlap_group"] = f"group-{i + 1}"
    return selected


def _overlaps(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    return not (a["end_time"] <= b["start_time"] or b["end_time"] <= a["start_time"])
