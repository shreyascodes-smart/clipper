from app.services.editorial import compose
from app.services.segmentation import generate_candidates
from app.services.moments import takeaway


def test_centered_copy_does_not_change_source():
    words = [{"start":i*.24,"end":i*.24+.2,"word":word} for i,word in
             enumerate("You have be your best self when you're least motivated.".split())]
    lines = compose([{"words":words}],0,{"layout":"center","typeface":"book"},str)
    text = " ".join(line.split("}")[-1].strip() for line in lines)
    assert text == "You have to be your best self when you're least motivated."
    assert words[1]["word"] == "have"
    assert all("540,960" in line and r"\N" not in line for line in lines)


def test_sparse_layout_has_no_foreground_caption():
    assert not compose([{"words":timed("This is a short sentence.")}],0,
                       {"layout":"behind","depth":"serif"},str)


def test_takeaway():
    filler = "Gotta do this, gotta do this, gotta do this."
    lesson = "They don't put the work behind the dream."
    assert takeaway(filler, filler) == ""
    assert takeaway(filler+" "+lesson, filler) == lesson
    assert takeaway("Yes, like man, you, you did this to me.", "") == ""


def timed(text):
    return [{"word": word, "start": i*.7, "end": i*.7+.55}
            for i,word in enumerate(text.split())]


def test_question_requires_an_answer(monkeypatch):
    monkeypatch.setattr("app.services.moments.rerank", lambda *args: None)
    question = "How do you keep going when motivation disappears?"
    answer = "I set my alarm and put my shoes by the door. I always start with a small action."
    def find(text):
        return generate_candidates(timed(text),style="podcast",min_score=0)
    assert not find(question)
    assert "question and response" in find(question+" "+answer)[0]["explanation"]
    assert all("question and response" not in c["explanation"] for c in find(answer))
    assert all("question and response" not in c["explanation"]
               for c in find("You know what I mean, right? "+answer))


def test_quote_requires_exact_words():
    phrase = "Start with a small action."
    def compose_text(emphasis):
        return "".join(compose([{"words":timed(phrase)}],0,{"emphasis":emphasis},str))
    assert "ACD8EF" in compose_text(phrase)
    assert "ACD8EF" not in compose_text("Start with a large action.")


def test_question_keeps_the_reversal(monkeypatch):
    monkeypatch.setattr("app.services.moments.rerank", lambda *args: None)
    hook="How did you recover from losing the race?"
    answer="I thought I needed to train harder every day. But I learned that rest matters more than extra miles."
    result=generate_candidates(timed(hook+" "+answer+" Let me explain."),style="podcast",min_score=0)
    assert result[0]["hook"]==hook
    assert result[0]["transcript_excerpt"].endswith("extra miles.")
    assert result[0]["factor_scores"]["Ending strength"]>0


def test_complete_short_exchange_before_next_prompt(monkeypatch):
    monkeypatch.setattr("app.services.moments.rerank",lambda *args: None)
    question="Was there anyone you feared as a competitor?"
    answer="No, I trained every morning before anyone else was awake."
    other="Tell me about your childhood in the city. We lived by a river and walked to school."
    words=timed(" ".join((question,answer,other)))
    pick=generate_candidates(words,style="podcast",min_score=0)[0]
    assert pick["transcript_excerpt"]==question+" "+answer
    assert "answer ends before next prompt" in pick["explanation"]
    assert pick["duration"]<17
    assert not generate_candidates(words,style="podcast",min_duration=17,custom=True,min_score=0)


def test_dependent_question_and_long_title(monkeypatch):
    from app.services.story import title
    monkeypatch.setattr("app.services.moments.rerank",lambda *args: None)
    text="How do you do that? I learned to train every day before everyone else was awake."
    assert not any(c["hook"]=="How do you do that?" for c in generate_candidates(timed(text),min_score=0))
    long="What did you learn about your performance when you stopped comparing yourself with others?"
    assert len(title(long))<=78 and long.startswith(title(long)[:-1]+" ")


def test_hinglish_prompt_boundary():
    from app.services.story import next_topic
    assert next_topic("Aap pressure mein kaise perform karte ho?")
    assert next_topic("आप दबाव में कैसे खेलते हैं?")
    assert not next_topic("You train every day, right?")


def test_spoken_intro_and_asr_fragment():
    from app.services.story import INTRO, MISSING_VERB
    assert INTRO.search("On today's episode we have a special guest.")
    assert not INTRO.search("This episode changed how I train.")
    assert MISSING_VERB.search("If I can't do this, I can't anything.")
    assert not MISSING_VERB.search("If I can't do this, I can't do anything.")
