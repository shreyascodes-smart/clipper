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
