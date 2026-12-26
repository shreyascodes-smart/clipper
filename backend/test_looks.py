from app.services.looks import LOOKS, resolve, select_look, shortlist
from app.services.editorial import compose, timed_phrases
from app.services.depth import camera


def test_look_selection_and_overrides():
    assert select_look([], "Why do you train so hard? I enjoy it.", 20)=="podcast"
    assert select_look([], "Never give up.", 10)=="drive"
    assert select_look([], "Why did you quit? I learned a lesson.", 24)=="gold"
    assert shortlist("gold,pulse,gold,bad")==["gold","pulse"]
    result=resolve(dict(looks="portrait,journal",zoom="off",layout="match"),"Why?",25)
    assert result["looks"] in ("portrait","journal")
    assert result["zoom"]=="off" and result["layout"]=="lower"
    assert resolve({"typeface":"book"},"Hello",4)=={"typeface":"book"}


def test_preview_phrases_match_all_looks():
    words=[(0,.35,"The"),(.35,.8,"only"),(.8,1.2,"limit."),(1.8,2.4,"You.")]
    segments=[{"words":[dict(start=a,end=b,word=w) for a,b,w in words]}]
    plan=list(timed_phrases(words,True))
    effects={"still":r"\pos","line":r"\fscx0","rise":r"\move","snap":r"\fscx92",
             "track":r"\t(","frame":r"\p1"}
    for key in LOOKS:
        look=resolve({"looks":key},"",3)
        if key=="inset":
            assert look["depth"]=="serif" and look["layout"]=="preset"
            assert "iclip" in "".join(compose(segments,0,{**look,"inset":True,"duration":3},str))
            continue
        lines=compose(segments,0,look,str)
        assert effects[look["graphic"]] in "".join(lines)
        assert [line.split(",")[1:3] for line in lines if line.startswith("Dialogue: 1,")]==[
            [str(g["start"]),str(g["end"])] for g in plan]
        assert bool(camera([(1,"limit")],look["zoom"],30))==(look["zoom"]!="off")
