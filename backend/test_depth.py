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
