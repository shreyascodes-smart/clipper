from app.services.editorial import compose
from app.services.segmentation import generate_candidates
from app.services.moments import takeaway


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
