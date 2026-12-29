from app.services.depth import accents, camera, merge_titles


def test_sparse_accents():
    segments = [{"words":[{"word":word,"start":t,"end":t+.5}
                          for t,word in enumerate("Focus attention discipline moments speech meaningful grow progress effort choices action challenge purpose".split())]}]
    assert accents(segments,0,15,"","focus")==[(0,"Focus")]
    assert not accents(segments,0,15,"","absent")
    assert len(accents(segments,0,15,"discipline"))==1
    selected = accents(segments,0,30,"discipline")
    assert selected[1][0]-selected[0][0]>=8
    assert camera(selected,"off",30)==""
    assert camera([],"soft",30)==""


def test_depth_preserves_unrelated_words(tmp_path):
    path = tmp_path/"titles.ass"
    row="Dialogue: 1,0:00:02.00,0:00:03.00,Default,,0,0,0,,"
    path.write_text(row+"FOCUS\n"+row+"YOUR ATTENTION\n")
    merge_titles(path,[row+"{style}FOCUS\n"])
    assert path.read_text().count("FOCUS")==1
    assert "YOUR ATTENTION" in path.read_text()


def test_adaptive_depth_guards_each_letter():
    import numpy as np
    from app.services.depth import placement
    clear=np.zeros((448,256),np.float32)
    clear[181:320,90:165]=1
    fit=placement([clear],"SUCCESS","bodoni",True)
    assert fit and fit[1]==540
    side=clear.copy()
    side[115:330,103:240]=1
    fit=placement([clear,side],"WORK","condensed",True)
    assert fit and 150<fit[1]<400
    covered=clear.copy()
    covered[115:330,:]=1
    assert placement([clear,covered],"COMFORT","condensed",True) is None


def test_accent_ignores_filler_but_respects_manual_target():
    segments=[{"words":[dict(word=w,start=i,end=i+.4) for i,w in enumerate(
        "whatever somebody something fear".split())]}]
    assert accents(segments,0,6,"")==[(3,"fear")]
    assert accents(segments,0,6,"","whatever")==[(0,"whatever")]


def test_accent_priority_comes_from_the_passage():
    segments=[{"words":[dict(word=w,start=i,end=i+.4) for i,w in enumerate(
        "comfort बनावट. café.".split())]}]
    assert accents(segments,0,6,"बनावट")==[(1,"बनावट")]
    assert accents(segments,0,6,"café")==[(2,"café")]
    assert accents(segments,0,6,"","comfort")==[(0,"comfort")]


def test_search_follows_space_across_formats_and_cuts():
    import numpy as np
    from app.services.depth import placement
    left=np.zeros((448,256),np.float32)
    left[:,:142]=1
    right=np.fliplr(left)
    for aspect in (9/16,1,16/9):
        for face in ("condensed","bodoni","modern"):
            a=placement([left],"GROW",face,False,aspect)
            b=placement([right],"GROW",face,False,aspect)
            assert a and b and b[1]<540<a[1]
            assert placement([left,right],"GROW",face,False,aspect) is None
    pair=left.copy()
    pair[:,64:192]=0
    pair[:,192:]=1
    middle=placement([pair],"MIND","condensed",True)
    assert middle and abs(middle[1]-540)<50


def test_model_failure_falls_back_without_swallowing_cancellation(monkeypatch):
    import pytest
    from app.services import depth
    def broken(*args):
        raise RuntimeError("model error")
    monkeypatch.setattr(depth,"model",lambda:object())
    monkeypatch.setattr(depth,"cue_masks",broken)
    args=(None,0,4,[(1,"COURAGE")],"bold","",30,"ffmpeg",None,str)
    assert not depth.titles(*args,None)
    lines=depth.titles(*args,None,sparse=True)
    assert len(lines)==1 and "COURAGE" in lines[0] and "iclip" not in lines[0]
    with pytest.raises(InterruptedError):
        depth.titles(*args,lambda:True,sparse=True)


def test_nonfinite_or_missing_mask_uses_readable_fallback(monkeypatch):
    from types import SimpleNamespace
    import numpy as np
    from app.services import depth
    class InvalidMask:
        def get_inputs(self):
            return [SimpleNamespace(name="image")]
        def run(self,*args):
            return [np.full((448,256),np.nan)]
    monkeypatch.setattr(depth,"model",InvalidMask)
    def decode(*args,**kwargs):
        return SimpleNamespace(stdout=bytes(24*448*252*3),returncode=0)
    lines=depth.titles(None,0,4,[(1,"Focus")],"serif","",30,"ffmpeg",decode,str,None,sparse=True)
    assert len(lines)==1 and "FOCUS" in lines[0] and "iclip" not in lines[0]
