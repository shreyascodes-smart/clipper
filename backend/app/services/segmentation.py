"""Candidate moment segmentation + multi-factor viral scoring (local, heuristic)."""
import re
from .story import DEPENDENT, INTRO, MISSING_VERB, contextual_score, next_topic, title, direct_question
from .story import Preference, story_score, suggestions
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
        cut = text.rstrip().endswith((".", "!", "?", "？", "…"))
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
    style: str = "auto", custom: bool = False, focus: str = "", audio_path=None,
    preference: Preference = "balanced",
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
    from .dialogue import audio_samples, landing, verify_exchanges
    samples = audio_samples(audio_path)
    boundaries = []
    for index,sentence in enumerate(sentences):
        following = sentences[index+1]["start"] if index+1<len(sentences) else (
            len(samples)/16000 if samples is not None else sentence["end"])
        boundaries.append(landing(samples,sentence["end"],following))
    promo = re.compile(r"\b(sponsored by|use (my|our) code|link in the description|subscribe to|like and subscribe|thanks for watching|welcome back to)\b",re.I)
    weak_end = re.compile(r"^(?:yeah|yes|okay|right|exactly|correct|absolutely|i (?:agree|know)|you know|thank you|that's (?:it|right)|हां|हाँ)[.!। ]*$",re.I)
    insight = re.compile(r"\b(more than|less than|rather than|instead of|realized|learned|taught|changed|only way|that's (?:why|how)|difference between|what matters|never|unless|without|इसलिए|सीखा|कभी)\b",re.I)
    setup = re.compile(r"\b(?:here(?:'s| is) (?:why|how|the (?:thing|reason|problem))|let me (?:explain|tell you)|the (?:reason|answer|problem) is|what happened next|there are (?:two|three|four) (?:things|reasons)|first of all|for example|you know what i mean|and then|is going to|used to|have to|going to|which is|was that|मतलब|जैसे कि)[.!। ]*$",re.I)
    bridge = re.compile(r"^(?:but (?:then|the|what|i|you)|until|except|instead|that's (?:why|how)|which (?:is|means)|the point is|so i (?:realized|learned)|लेकिन|इसलिए)\b",re.I)
    conversational = style in ("auto","podcast")
    questions = [direct_question(s["text"]) for s in sentences]
    prompts = [next_topic(s["text"]) or (questions[k] and not s["text"].endswith(("?","？")))
               for k,s in enumerate(sentences)]
    cands = []
    for i,first in enumerate(sentences):
        previous = sentences[i-1]["end"] if i else 0
        start = max(0,first["start"]-min(.09,max(0,first["start"]-previous)*.4))
        opening = first["text"]
        if style in ("auto","podcast") and re.match(
                r"^(?:excuse me|sorry|pardon me|you can (?:also )?do other things|the other (?:thing|one)|as (?:i|we) said|and so on)\b",opening,re.I):
            continue
        if style in ("podcast","auto") and i and (
                re.match(r"^(?:in fact,? |so,? |and |but )?(?:if you do (?:that|this)|that person|this (?:one|behavior)|as i (?:said|mentioned)|it also turns out|that's (?:what|how|why)|in other words)\b",opening,re.I)
                or (sentences[i-1]["text"].endswith((",","—",":")) and first["start"]-previous<.6)
                or (opening.endswith(",") and opening[:1].islower())):
            continue
        imperative = bool(commands.search(opening))
        direct = questions[i]
        question = direct or opening.endswith(("?", "？"))
        if conversational and DEPENDENT.match(opening):
            continue
        tokens_open = re.findall(r"[\w'\u0900-\u0963]+",opening.casefold())
        # A tag, restarted question, or context-free follow-up makes a poor hook.
        stutter = len(tokens_open)>=5 and len(set(tokens_open))/len(tokens_open)<.73
        dangling = re.search(r"\b(like|through|going to|about the|you know|and then|is it|right|or what)\?$",opening,re.I)
        unclear = question and (stutter or dangling or first["word_count"]<4 or
                                re.search(r"\b(it|that|this) (i|you|he|she) (go|do|did)\b",opening,re.I))
        if unclear and style in ("auto","podcast") and len(sentences)>4:
            continue
        incomplete = bool(weak.search(opening)) or len(opening.split())<3
        base, factors = score_candidate(sentences,i,start,first["end"],weights,scene_times)
        energy, nwords, silence = 0,0,0
        parts = []
        for j in range(i,len(sentences)):
            last = sentences[j]
            end = last["end"]
            dur = end-start
            gap = last["start"]-sentences[j-1]["end"] if j>i else 0
            if conversational and j>i and prompts[j] and nwords>=8:
                break
            if j>i and last["start"]-start>=min_duration and (
                    gap>1.65 or last["text"].endswith("?") and gap>.28 or
                    re.match(r"^(so you|okay|all right|hang on)\b",last["text"],re.I)):
                break
            if dur>max_duration+.1 or gap>2.6 or promo.search(last["text"]) or INTRO.search(last["text"]):
                break
            if j>i and question and last["text"].endswith(("?","？")) and nwords>=first["word_count"]+8:
                break
            silence += max(0,gap)
            parts.append(last["text"])
            energy += sum(w.get("energy",0) for w in last["words"])
            nwords += last["word_count"]
            turn_end = conversational and direct and j>i and nwords>=first["word_count"]+10 and (
                j+1==len(sentences) or prompts[j+1])
            brief = turn_end and not custom and dur>=8
            if (dur<min_duration-.001 and not brief) or nwords<4:
                continue
            tail = parts[-1].strip()
            if questions[j] or MISSING_VERB.search(tail) or setup.search(tail) or (question and (j==i or nwords-first["word_count"]<4)):
                continue
            if re.search(r"\b(?:we(?:'ll| will) (?:get to|talk about)|i'll (?:explain|describe)|so on and so forth|in a moment|later on)\b",tail,re.I):
                continue
            fragment = re.match(r"^it (?:also )?turns out (?:this|that)\b",tail,re.I)
            if fragment and "," in tail and not re.search(r"\b(?:is|are|can|will|has|have|does|makes|helps|leads|was|were)\b",tail[fragment.end():],re.I):
                continue
            pause = sentences[j+1]["start"]-end if j+1<len(sentences) else .45
            closed = tail.endswith((".","!","।")) and not tail.endswith("...")
            if tail.endswith(("?","？",",","...","…",":","-","—")) or (not closed and pause<.55):
                continue
            if weak_end.match(tail) or re.search(r"\b(and|the|a|to|but|because|when|of|that|with|if|or|which|my|your|an|और|लेकिन|क्योंकि)[.!। ]*$",tail,re.I):
                continue
            # A long ASR segment can break at 18s even in the middle of a thought.
            if not closed and (last["word_count"]<4 or j+1==len(sentences) and not boundaries[j][1]):
                continue
            end,quiet = boundaries[j]
            dur = end-start
            if custom and dur>max_duration+.001:
                continue
            passage = " ".join(parts)
            tension = len(set(cues.findall(passage.lower())))
            resolution = bool(turn.search(" ".join(parts[-2:])))
            contrast = bool(turn.search(passage))
            echo = len({w for w in re.findall(r"\w{5,}",opening.lower()) if w in tail.lower()}) if i!=j else 0
            complete = quiet or (closed and pause>=.18) or pause>.58 or j==len(sentences)-1
            repeated = sum(bool(commands.match(p)) for p in parts)
            lesson = bool(re.search(r"\b(important|learned|realized|decided|better|everything|answer\w*|had to|taught|reason|that's where|that's why)\b",tail,re.I))
            arc = (tension>=2 and contrast and lesson and dur>=20)
            challenge = imperative and repeated>=2 and dur<=21
            payoff_bonus = 17*arc + 19*challenge + 8*lesson
            ideal = (min_duration+max_duration)/2 if custom else (13 if style=="impact" or style=="auto" and imperative else 43)
            fit = max(0,1-abs(dur-ideal)/ideal)
            punch = imperative or question or bool(cues.search(opening))
            takeaway = closed and 4<=last["word_count"]<=24 and bool(insight.search(tail) or echo or lesson)
            payoff = takeaway or resolution or echo or bool(cues.search(tail)) or lesson or challenge
            payoff_bonus += 14*takeaway + 8*quiet - 12*(not closed) - 15*(pause<.08 and j+1<len(sentences))
            if i and sentences[i-1]["text"].endswith(("?","？")) and style in ("auto","podcast"):
                payoff_bonus -= 12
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
            if quiet: reasons.append("verified audio pause")
            elif complete: reasons.append("natural pause")
            tag = re.search(r"\b(?:right|ok|okay|you know|isn't it|है ना)\?$",opening,re.I)
            self_talk = re.match(r"^(?:(?:why|how|what|when) )?(?:can't|can|should|do|am|did|would) i\b",opening,re.I)
            exchange = (question and bool(direct) and not tag and not self_talk and j>i and 4<=first["word_count"]<=26
                        and first["end"]-start<=10 and sentences[i+1]["start"]-first["end"]<2.5
                        and not parts[1].endswith("?") and nwords-first["word_count"]>=10
                        and closed and first["end"]-start<dur*(.49 if brief else .42))
            if dur<min_duration-.001 and not exchange:
                continue
            cands.append(dict(exchange=exchange,turn_end=turn_end, start_time=round(start,3),end_time=round(end,3),duration=round(dur,3),
                score=score,title=title(opening),hook=opening,explanation=" · ".join(reasons),
                transcript_excerpt=passage,factor_scores={**vars(factors),"payoff":float(bool(payoff)),
                "ending":float(complete),"pacing":fit,"Audio pause":int(quiet)*100,
                "Closing insight":int(takeaway)*100},source_sentence_index=i,last_sentence=j))

    from .moments import rerank
    rerank(cands, sentences, focus.strip())
    # Compare alternative endings of the same opening after semantic scoring.
    # A pause before the reversal is often the most tempting false ending.
    best_close = {}
    for c in cands:
        i,j = c["source_sentence_index"],c["last_sentence"]
        f = c["factor_scores"]
        hook = c["hook"]
        question = hook.endswith(("?","？"))
        strong = (c["exchange"] or commands.search(hook) or cues.search(hook)
                  or insight.search(hook) or re.search(r"\b(?:lost|failed|cost me|no one|nobody|best way|biggest mistake|most important)\b",hook,re.I))
        dependent = weak.search(hook) or re.match(r"^(?:he|she|they|it|this|these|those) (?:was|is|were|did|said|does)\b",hook,re.I)
        opening = 8*bool(strong) - 13*bool(dependent) - 7*(len(hook.split())>24)
        if re.match(r"^the (?:best|easiest|fastest|only) way to\b",hook,re.I):
            opening += 8
        if c["exchange"] and f.get("Answer relevance",30)>=25:
            opening += 5
        if question and not c["exchange"] and not strong:
            opening -= 6
        following = sentences[j+1] if j+1<len(sentences) else None
        reversal = bool(following and following["start"]-sentences[j]["end"]<1.3
                        and bridge.search(following["text"]))
        close = (f["Closing insight"]*.10 + f.get("Closing relevance",0)*.12
                 + 4*f["ending"] - 17*reversal)
        earlier = best_close.get(i,0)
        best_close[i] = max(earlier,close)
        adjustment = opening + close - 6 - 1.4*max(0,earlier-close)
        f.update({"Opening strength":max(0,50+opening*5),"Ending strength":min(100,max(0,round(close*4)))})
        c["score"] = round(max(0,c["score"]+min(0,adjustment) +
                               min(38,max(0,adjustment))*(100-c["score"])/40),1)
        if opening>0 and close>=10:
            c["explanation"] += " · strong hook and closing thought"
    if style in ("auto","podcast"):
        verify_exchanges(cands,sentences,samples,min(32,max(12,max_candidates*2)))
    for c in cands:
        if conversational:
            contextual_score(c,sentences)
        c["tight_turn"]=bool(c.pop("turn_end") and c["exchange"] and samples is not None
            and not c["factor_scores"]["Audio pause"] and c["end_time"]-sentences[c["last_sentence"]]["end"]<.12)
        if c["tight_turn"]:
            c["score"]=max(0,c["score"]-6)
            c["explanation"]+=" · tight speaker change, review ending"
        story_score(c,preference,custom)
        if c.pop("exchange") and style in ("auto","podcast"):
            relevance = c["factor_scores"].get("Answer relevance", 30)
            if relevance >= 18:
                addressed = bool(re.search(r"\b(you|your|आप|तुम|aap|tum)\b",c["hook"],re.I))
                bonus = (10+6*addressed if style=="podcast" else 5+3*addressed) + min(5,relevance/10)
                bonus += 3*(c["factor_scores"]["Closing insight"]>0)
                c["score"] = round(c["score"]+(100-c["score"])*bonus/40,1)
                c["explanation"] += " · question and response"
    # Prefer clean exits over apparently strong lines running straight into speech.
    if samples is not None and any(c["factor_scores"]["Audio pause"] for c in cands):
        cands = [c for c in cands if c["factor_scores"]["Audio pause"] or c["tight_turn"] or
                 c["end_time"]-sentences[c["last_sentence"]]["end"]>=.12]
    cands = [c for c in cands if c["score"] >= min_score]
    cands.sort(key=lambda c: -c["score"])
    selected: List[Dict[str, Any]] = []
    for c in cands:
        overlap = False
        for s in selected:
            if "_vector" in c:
                import numpy as np
                a,b = c["_vector"],s["_vector"]
                if (a @ b > .88 * np.linalg.norm(a) * np.linalg.norm(b) or
                        c["_ending"] @ s["_ending"]>.87):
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
        options=suggestions(c["transcript_excerpt"],c["hook"],c.get("topic"))
        headline=c.pop("_headline",None)
        if headline in options and not (c["hook"].endswith(("?","？")) and len(c["hook"])<=78):
            c["title"]=headline
        elif options and (len(c["hook"])>78 or c.get("topic")==options[0]):
            c["title"]=options[0]
        c.pop("_vector",None)
        c.pop("_ending",None)
        c.pop("tight_turn",None)
        c["rank"] = i + 1
        c["overlap_group"] = f"group-{i + 1}"
    return selected


def _overlaps(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    return not (a["end_time"] <= b["start_time"] or b["end_time"] <= a["start_time"])
