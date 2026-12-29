"""Conversation boundaries shared by speech ranking and editorial review."""
import re

DIRECT = re.compile(
    r"^(?:(?:so|and|but|then)[, ]+)?(?:what|why|how|when|where|who|which|can|could|would|"
    r"do|does|did|should|is|are|was|were|has|have|had|will|क्या|कैसे|क्यों|कब|आप|तुम|"
    r"kaise|kya|kyun|aap|tum|kab|kahan|kis)\b",re.I)
PROMPT = re.compile(
    r"^(?:tell (?:me|us) about|walk (?:me|us) through|my next question|let's (?:move|talk)|"
    r"moving on|on (?:a different|another) (?:note|topic)|अगला सवाल|agla sawaal|ab baat karte)\b",re.I)
DEPENDENT = re.compile(
    r"^(?:(?:so|and|then|but)[, ]+)?(?:(?:how|why|what|when) (?:do|did|does|can|would) "
    r"(?:you|we|they|he|she) (?:do|say|know|build|mean by) (?:that|it|this)|"
    r"what (?:is|was|about) (?:that|it|this)(?: story)?|how did this come up|"
    r"what do you think|what can (?:you|we|i) do|aur phir|फिर क्या हुआ)[ ?？.!।]*$",re.I)
CONTINUATION = re.compile(
    r"^(?:to (?:talk|do|get|make|see|have|be|try|understand)\b|which ones\b|"
    r"(?:something|for me) (?:for me |like )?like\b|(?:so |and )?you know\b)",re.I)
RESTART = re.compile(r"\b([^\W\d_]+)(?:[ ,]+\1){2,}\b",re.I)
INTRO = re.compile(r"\b(?:this (?:podcast|episode) is (?:like |a |an )*(?:masterclass|deep dive)|"
                   r"on (?:today's|this) (?:podcast|episode)|our guest today|welcome to the show)\b",re.I)
MISSING_VERB = re.compile(r"\b(?:can't|cannot|couldn't|won't|didn't|wouldn't) "
                          r"(?:anything|nothing|everything|something)[.! ]*$",re.I)


def next_topic(text):
    return bool(PROMPT.match(text) or (
        text.endswith(("?","？")) and DIRECT.match(text) and len(text.split())>=4
        and not re.search(r"\b(?:right|okay|you know|है ना)\?$",text,re.I)))


def title(text):
    """Keep the hook verbatim. Only shorten the display title at a word boundary."""
    if len(text)<=78:
        return text
    return (text[:78].rsplit(" ",1)[0] if " " in text[:78] else text[:77]).rstrip(" ,:;—")+"…"


def contextual_score(c, sentences):
    i,j=c["source_sentence_index"],c["last_sentence"]
    hook=c["hook"]
    tail=sentences[j]["text"]
    penalty=0
    if CONTINUATION.match(hook) or hook.endswith((",","…","-")):
        penalty+=16
    if RESTART.search(c["transcript_excerpt"]):
        penalty+=22
    if len(re.findall(r"\b(?:like|you know|i mean|um|uh|मतलब|matlab)\b",hook,re.I))>=2:
        penalty+=12
    if re.match(r"^(?:like|and (?:it's|it is) something|you know|i mean)\b",tail,re.I):
        penalty+=9
    if i and sentences[i-1]["text"].endswith((",","—")):
        penalty+=8
    # Relative to this answer, does the last sentence wander away from both
    # the question and the supporting explanation?
    drift=c["factor_scores"].get("Topic drift",0)
    penalty+=min(14,max(0,drift-18)*.5)
    if penalty:
        c["score"]=max(0,round(c["score"]-penalty,1))
    if c.get("turn_end") and c["exchange"]:
        c["explanation"]+=" · answer ends before next prompt"
        c["score"]=round(c["score"]+(100-c["score"])*.33,1)
        if c["duration"]<=20:
            c["score"]=round(c["score"]+(100-c["score"])*.25,1)
