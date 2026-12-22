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
        # Whisper sometimes omits punctuation but capitalizes the next utterance.
        token = w["word"].strip()
        restart = token[:1].isupper() and token.lower() not in {"i","i'm","i've","i'll"} and len(cur)>=4
        command_after_comma = (cur and cur[-1]["word"].endswith(",") and
                               token.lower() in {"get","go","stop","never","start","don't","cut","think"})
        if cur and (command_after_comma or w["start"]-cur[-1]["end"] > .62 or restart and
                    (w["start"]-cur[-1]["end"]>.18 or token.lower() in {"get","stop","never","don't","why","how","what","start","it's","so","that's"})):
            sentences.append(_finalize(cur))
            cur = []
        cur.append(w)
        text = w.get("word", "")
        cut = text.rstrip().endswith((".", "!", "?", "…"))
        gap = w.get("start", 0) - (cur[0].get("start", 0) if cur else 0)
        if cut or text.rstrip().endswith("।") or (gap > 8 and text.endswith(",")) or gap > 18:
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
    style: str = "auto", custom: bool = False, focus: str = "",
) -> List[Dict[str, Any]]:
    weights = weights or DEFAULT_WEIGHTS
    sentences = _sentences_from_words(words)
    if not sentences:
        return []

    # Compare full passages ending at pauses or sentence boundaries.
    span = sentences[-1]["end"] - sentences[0]["start"]
    if not custom:
        if style == "podcast":
            min_duration = min(17, span*.7)
        elif style == "story":
            min_duration = min(30, span*.8)
        elif style == "impact":
            min_duration,max_duration = min(9,span*.7),19
        elif style=="auto":
            min_duration = min(9,min_duration)
    cues = re.compile(r"\b(never|hate|fear|pain|hardest|impossible|refuse|quit|failure|discipline|suffer|growth|love|afraid|lost|alone|die|worst|changed|struggle|fucking|dream|scared|despite|believe)\b",re.I)
    commands = re.compile(r"^(get|stop|start|go|cut|don't|never|imagine|think|listen|look|you (have|need|can't|must))\b",re.I)
    turn = re.compile(r"\b(but|until|instead|yet|finally|because|even though|realized|decided|learned|answer\w*|that's why|so I|what if|लेकिन|इसलिए)\b",re.I)
    weak = re.compile(r"^(and|or|but|so|like|yeah|well|uh|um|right|then|with|okay|you know|hang on|that|which|it's called)\b",re.I)
    cands = []
    for i,first in enumerate(sentences):
        start = first["start"]
        opening = first["text"]
        imperative = bool(commands.search(opening))
        question = opening.endswith(("?", "？"))
        incomplete = bool(weak.search(opening)) or len(opening.split())<3
        base, factors = score_candidate(sentences,i,start,first["end"],weights,scene_times)
        energy, nwords, silence = 0,0,0
        parts = []
        for j in range(i,len(sentences)):
            last = sentences[j]
            end = last["end"]
            dur = end-start
            gap = last["start"]-sentences[j-1]["end"] if j>i else 0
            if j>i and last["start"]-start>=min_duration and (
                    gap>1.65 or last["text"].endswith("?") and gap>.28 or
                    re.match(r"^(so you|okay|all right|hang on)\b",last["text"],re.I)):
                break
            if dur>max_duration+.001 or gap>2.6:
                break
            silence += max(0,gap)
            parts.append(last["text"])
            energy += sum(w.get("energy",0) for w in last["words"])
            nwords += last["word_count"]
            if dur<min_duration-.001 or nwords<4:
                continue
            tail = parts[-1].strip()
            pause = sentences[j+1]["start"]-end if j+1<len(sentences) else .45
            closed = tail.endswith((".","!","।")) and not tail.endswith("...")
            if tail.endswith(("?",",","...")) or (not closed and pause<.28):
                continue
            if re.search(r"\b(and|the|a|to|but|because|when|of|that|with|if|or)$",tail,re.I):
                continue
            passage = " ".join(parts)
            tension = len(set(cues.findall(passage.lower())))
            resolution = bool(turn.search(" ".join(parts[-2:])))
            contrast = bool(turn.search(passage))
            echo = len({w for w in re.findall(r"\w{5,}",opening.lower()) if w in tail.lower()}) if i!=j else 0
            complete = (closed and pause>=.18) or pause>.58 or j==len(sentences)-1
            repeated = sum(bool(commands.match(p)) for p in parts)
            lesson = bool(re.search(r"\b(important|learned|realized|decided|better|everything|answer\w*|had to|taught|reason|that's where|that's why)\b",tail,re.I))
            arc = (tension>=2 and contrast and lesson and dur>=20)
            challenge = imperative and repeated>=2 and dur<=21
            payoff_bonus = 17*arc + 19*challenge + 8*lesson
            ideal = (min_duration+max_duration)/2 if custom else (13 if style=="impact" or style=="auto" and imperative else 43)
            fit = max(0,1-abs(dur-ideal)/ideal)
            punch = imperative or question or bool(cues.search(opening))
            payoff = resolution or echo or bool(cues.search(tail)) or lesson or challenge
            long_opening = len(opening.split())>22
            if challenge:
                # Prefer the first command of a sequence, ending on another command.
                # Reward a repeated opening phrase and bookended instructions.
                tokens = re.findall(r"\w+", opening.lower())
                refrain = len(tokens)>=3 and any(
                    tokens[0] in line.lower().split() and line.lower().rstrip(".,!").endswith(tokens[-1])
                    for line in parts[1:3])
                payoff_bonus += 10*refrain + 5*(tail.split()[0].lower()==tokens[0] if tokens else False)
                payoff_bonus += min(13,repeated*2) + 9*bool(commands.match(tail))
                if i and commands.match(sentences[i-1]["text"]) and start-sentences[i-1]["end"]<1:
                    payoff_bonus -= 12
                if weak.search(tail):
                    payoff_bonus -= 15
            if re.match(r"^(he|she|they|it|that|this|those|them)\b",opening,re.I):
                payoff_bonus -= 10
            if re.match(r"^I (was|used to|never|had|hate|remember)\b",opening,re.I) and tension:
                payoff_bonus += 9
            score = (payoff_bonus + base*.24 - 12*long_opening + 6*(pause>.8) + 11*punch + 5*question + 7*imperative + min(14,4*tension)
                     + 7*contrast + 13*bool(payoff) + 11*complete + 5*closed + 10*fit
                     + min(6,energy/max(1,nwords)*45) - 15*incomplete - 20*silence/dur
                     - 8*(len(tail.split())<3) - 12*(not payoff and not complete))
            score = round(100*max(0,score)**2/(max(0,score)**2+70**2),1)
            reasons = ["direct challenge" if imperative else "opening question" if question else "opening statement"]
            if arc: reasons.append("struggle to lesson")
            if challenge: reasons.append("repeated call to action")
            if tension: reasons.append("emotional stakes")
            if contrast: reasons.append("change of direction")
            if payoff: reasons.append("closing takeaway")
            if complete: reasons.append("natural pause")
            # A short command can stand on its own before an explanatory clause.
            if challenge and commands.match(tail):
                for k,w in enumerate(last["words"]):
                    if k>=4 and w["word"].strip().lower() in {"because","which"} and w["start"]-start>=min_duration:
                        end = last["words"][k-1]["end"]
                        dur = end-start
                        passage = " ".join(parts[:-1]+[_finalize(last["words"][:k])["text"]])
                        break
            direct = re.match(r"^(?:(?:so|and|but|then)[, ]+)?(?:what|why|how|when|where|who|which|can|could|would|do|does|did|should|is|are|will|क्या|कैसे|क्यों|कब|आप|तुम|kaise|kya|kyun)\b",opening,re.I)
            tag = re.search(r"\b(?:right|ok|okay|you know|isn't it|है ना)\?$",opening,re.I)
            self_talk = re.match(r"^(?:why|how|what|when) (?:can'?t|can|should|do|am|did|would) i\b",opening,re.I)
            exchange = (question and bool(direct) and not tag and not self_talk and j>i and 4<=first["word_count"]<=26
                        and first["end"]-start<=10 and sentences[i+1]["start"]-first["end"]<2.5
                        and not parts[1].endswith("?") and nwords-first["word_count"]>=16
                        and closed and first["end"]-start<dur*.42)
            cands.append(dict(exchange=exchange, start_time=round(start,3),end_time=round(end,3),duration=round(dur,3),
                score=score,title=opening[:78],hook=opening,explanation=" · ".join(reasons),
                transcript_excerpt=passage,factor_scores={**vars(factors),"payoff":float(bool(payoff)),
                "ending":float(complete),"pacing":fit},source_sentence_index=i,last_sentence=j))

    from .moments import rerank
    rerank(cands, sentences, focus.strip())
    for c in cands:
        if c.pop("exchange") and style in ("auto","podcast"):
            relevance = c["factor_scores"].get("Answer relevance", 30)
            if relevance >= 18:
                addressed = bool(re.search(r"\b(you|your|आप|तुम|aap|tum)\b",c["hook"],re.I))
                bonus = (13+9*addressed if style=="podcast" else 3) + min(4,relevance/10)
                c["score"] = round(c["score"]+(100-c["score"])*bonus/40,1)
                c["explanation"] += " · question and response"
    cands = [c for c in cands if c["score"] >= min_score]
    cands.sort(key=lambda c: -c["score"])
    selected: List[Dict[str, Any]] = []
    for c in cands:
        overlap = False
        for s in selected:
            if "_vector" in c:
                import numpy as np
                a,b = c["_vector"],s["_vector"]
                if a @ b > .88 * np.linalg.norm(a) * np.linalg.norm(b):
                    overlap = True
                    break
            if _overlaps(c, s) or _jaccard(c["transcript_excerpt"], s["transcript_excerpt"]) > 0.55:
                overlap = True
                break
        if not overlap:
            selected.append(c)
        if len(selected) >= max_candidates:
            break

    for i, c in enumerate(selected):
        c.pop("_vector",None)
        c["rank"] = i + 1
        c["overlap_group"] = f"group-{i + 1}"
    return selected


def _overlaps(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    return not (a["end_time"] <= b["start_time"] or b["end_time"] <= a["start_time"])
