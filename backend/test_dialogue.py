import wave

import numpy as np

from app.services import dialogue
from app.services.segmentation import generate_candidates
from app.services.speaker import frame_shot


def test_asr_early_end_keeps_consonant_without_next_word(tmp_path):
    path = tmp_path/"voice.wav"
    audio = np.full(32000,1600,dtype="<i2")
    audio[18400:22400] = 0
    with wave.open(str(path),"wb") as f:
        f.setparams((1,2,16000,0,"NONE",""))
        f.writeframes(audio.tobytes())
    samples = dialogue.audio_samples(path)
    end,quiet = dialogue.landing(samples,1,1.4)
    assert quiet and 1.2 < end < 1.4
    assert dialogue.landing(samples,1,1)==(1,False)
    assert dialogue.landing(samples,2,3)==(2,False)


def test_repeated_voice_and_unpunctuated_handoff(monkeypatch):
    samples = np.tile(np.array([400,-400],dtype="<i2"),80000)
    words = [{"word":"speech","start":i*2,"end":i*2+1.5} for i in range(4)]
    vectors = iter(np.eye(2)[[0,1,1,0]])
    monkeypatch.setattr(dialogue,"embedding",lambda s:next(vectors))
    turns = dialogue.voice_turns(samples,0,words)
    assert turns==[(0,1.5,0),(2,5.5,1),(6,7.5,0)]
    rows = []
    for i in range(80):
        faces = []
        for side,x in enumerate((.24,.76)):
            patch = np.zeros((56,48),dtype="uint8")
            if side==int(20<=i<60):
                patch[33:48] = (i%2)*18
            faces.append((x,60,patch))
        rows.append((i/10,faces))
    assert frame_shot(rows,words,turns)==[(0,.24),(2,.76),(6,.24)]
    monkeypatch.setattr(dialogue,"embedding",lambda s:np.array([1.,0.]))
    assert dialogue.voice_turns(samples,0,words)==[(0,7.5,0)]


def test_keep_explanation_and_skip_promos(monkeypatch):
    monkeypatch.setattr("app.services.moments.rerank",lambda *args:None)
    text = ("Never stop learning new skills. Never give up your goals because "
            "the hardest lessons will change your life. Subscribe to our channel.")
    words = [{"word":w,"start":i*.8,"end":i*.8+.55} for i,w in enumerate(text.split())]
    clips = generate_candidates(words,style="impact",min_score=0)
    assert clips and clips[0]["transcript_excerpt"].endswith("change your life.")
    assert clips[0]["end_time"]<words[-4]["start"]
    assert all("Subscribe" not in c["transcript_excerpt"] for c in clips)


def test_rhetorical_question_holds_on_same_speaker():
    words=[dict(word="Why?",start=0),dict(word="Because",start=2)]
    for change in (False,True):
        rows=[]
        for i in range(45):
            faces=[]
            for side,x in enumerate((.25,.75)):
                patch=np.zeros((56,48),dtype="uint8")
                if side==int(change and i>=20):
                    patch[33:48]=(i%2)*18
                faces.append((x,60,patch))
            rows.append((i/10,faces))
        expected=[(0,.25),(2,.75)] if change else [(0,.25)]
        assert frame_shot(rows,words)==expected


def test_brief_backchannel_needs_visible_speech():
    rows=[]
    for i in range(61):
        faces=[]
        for side,x in enumerate((.24,.76)):
            patch=np.zeros((56,48),dtype="uint8")
            if side==int(i>=40):
                patch[33:48]=(i%2)*18
            faces.append((x,60,patch))
        rows.append((i/10,faces))
    turns=[(0,1.8,0),(2,2.6,1),(2.6,4,0),(4,6,1)]
    assert frame_shot(rows,[],turns)==[(0,.24),(4,.76)]
