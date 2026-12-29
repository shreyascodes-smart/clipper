"""Conversation boundaries shared by speech ranking and editorial review."""
import re
from typing import Literal

Preference = Literal["balanced","challenge","contrast","journey","lesson","interview"]

# Approximate duration and words per second measured on the four reference
# shorts. The interview profile follows the question and answer instead.
PROFILES = {"challenge":(12.6,3.17),"contrast":(24.6,2.32),
            "journey":(48,2.44),"lesson":(33.2,3.46)}
STAKES = re.compile(r"(?<!\w)(?:fear\w*|lost|failed|failure|pain|quit|afraid|struggled|impossible|"
                    r"dar|darr|haar|dard|mushkil|डर|हार|हारा|असफल|दर्द|मुश्किल)(?!\w)",re.I)
TURN = re.compile(r"(?<!\w)(?:but|until|instead|then i|yet|rather than|lekin|magar|phir|"
                  r"लेकिन|मगर|फिर|बल्कि)(?!\w)",re.I)
RESULT = re.compile(r"(?<!\w)(?:learned|realized|understood|decided|won|changed|that's why|"
                    r"ab samajh|samajh aaya|seekha|jeeta|isliye|समझ आया|सीखा|जीता|इसलिए|बदल गया)(?!\w)",re.I)
COMMAND = re.compile(r"^(?:get|go|never|don't|stop|start|keep|focus|karo|mat|करो|मत|रुको|चलो)(?!\w)",re.I)


def story_score(c,preference,custom):
    text=c["transcript_excerpt"]
    stakes=STAKES.search(text)
    turn=TURN.search(text,stakes.end() if stakes else 0)
    result=RESULT.search(text,turn.end() if turn else stakes.end() if stakes else 0)
    arc=bool(stakes and turn and result)
    if arc:
        c["explanation"]+=" · challenge, turning point and result"
        c["score"]+=(100-c["score"])*.14
    if preference=="balanced":
        c["score"]=round(c["score"],1)
        return
    if preference=="interview":
        fit=float(c["exchange"])
    else:
        duration,rate=PROFILES[preference]
        shape={"challenge":bool(COMMAND.search(c["hook"])),
               "contrast":bool(TURN.search(text) or re.search(r"\d+%|without|बिना",text)),
               "journey":1 if arc else .5 if stakes and result else 0,
               "lesson":bool(result or c["factor_scores"]["Closing insight"])}[preference]
        cadence=max(0,1-abs(len(text.split())/c["duration"]-rate)/rate)
        length=max(0,1-abs(c["duration"]-duration)/duration)
        fit=(.8 if custom else .5)*shape+.2*cadence+(0 if custom else .3*length)
    c["factor_scores"]["Reference fit"]=round(100*fit)
    c["score"]=round(.82*c["score"]+18*fit,1)
    c["explanation"]+=" · "+preference+" preference"


def suggestions(passage,hook,preferred):
    """Offer complete lines from this clip, never generated dialogue."""
    lines=re.split(r"(?<=[.!?।？])\s+",passage or "")
    choices=[]
    for line in lines:
        if (line==hook or not 3<=len(line.split())<=14 or len(line)>78
                or not line.endswith((".","!","।","?","？"))
                or DEPENDENT.match(line) or CONTINUATION.match(line)
                or RESTART.search(line) or MISSING_VERB.search(line)
                or re.match(r"^(?:and|so|well|like|um|yeah|okay|aur|तो|और|i think it|that's a great|which is)(?!\w)",line,re.I)
                or re.search(r"\b(?:it|that|this)\b.*\b(?:it|that|this)[.!?]$",line,re.I)):
            continue
        weight=4*(line==preferred)+2*bool(RESULT.search(line) or COMMAND.search(line))
        weight+=bool(STAKES.search(line) or TURN.search(line))
        choices.append((weight,line))
    return list(dict.fromkeys(line for _,line in sorted(choices,key=lambda item:-item[0])))[:3]

DIRECT = re.compile(
    r"^(?:(?:so|and|but|then)[, ]+)?(?:what|why|how|when|where|who|which|can|could|would|"
    r"do|does|did|should|is|are|was|were|has|have|had|will|क्या|कैसे|क्यों|कब|आप|तुम|"
    r"kaise|kya|kyun|kyu|kyon|aap|tum|kab|kahan|kis|किस|कहाँ|कौन|आपने|तुमने)(?!\w)",re.I)
PROMPT = re.compile(
    r"^(?:tell (?:me|us) about|walk (?:me|us) through|my next question|let's (?:move|talk)|"
    r"moving on|on (?:a different|another) (?:note|topic)|अगला सवाल|agla sawaal|ab baat karte)(?!\w)",re.I)
DEPENDENT = re.compile(
    r"^(?:(?:so|and|then|but)[, ]+)?(?:(?:how|why|what|when) (?:do|did|does|can|would) "
    r"(?:you|we|they|he|she) (?:do|say|know|build|mean by) (?:that|it|this)|"
    r"what (?:is|was|about) (?:that|it|this)(?: story)?|how did this come up|"
    r"what do you think|what can (?:you|we|i) do|aur phir|फिर क्या हुआ|"
    r"did you (?:not )?(?:enjoy|like|feel) (?:that|it)(?: as well)?|"
    r"(?:do|did|can) you (?:\w+ ){1,2}(?:it|that) or (?:does|did|can) (?:that|it) \w+ (?:it|that)|"
    r"what (?:got|brought) (?:you|me) out of (?:it|that)|aisa kyun|ऐसा क्यों)[ ?？.!।]*$",re.I)
CONTINUATION = re.compile(
    r"^(?:to (?:talk|do|get|make|see|have|be|try|understand)\b|which (?:ones|is,)\s|"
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


def direct_question(text):
    # Hindi ASR sometimes uses a danda even for a direct interviewer prompt.
    if text.endswith(("?","？")):
        return bool(DIRECT.match(text) or re.search(r"(?<!\w)(?:kaise|kyun|kyon|क्यों|कैसे|कब|कहाँ)(?!\w)",text,re.I))
    return bool(re.match(r"^(?:आप|तुम|आपने|तुमने|aap|tum|aapne|tumne)(?!\w)",text,re.I)
                and re.search(r"(?<!\w)(?:kaise|kyun|kyon|क्यों|कैसे|कब|कहाँ)(?!\w)",text,re.I)
                and text.endswith(("।",".")))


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
