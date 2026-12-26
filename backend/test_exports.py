from types import SimpleNamespace
from app.services import exports


def test_export_collisions(tmp_path,monkeypatch):
    monkeypatch.setattr(exports,"ROOT",tmp_path/"exports")
    monkeypatch.setattr(exports,"project_dir",lambda pid:tmp_path/pid)
    one=exports.folder("first","Podcast: / India")
    assert one.name=="Podcast India"
    assert exports.folder("second","podcast india").name=="podcast india (2)"
    assert exports.folder("first","renamed")==one
    assert exports.clean("CON.")=="_CON"
    source=tmp_path/"cache.mp4"
    source.write_bytes(b"v1")
    source.with_suffix(".srt").write_bytes(b"captions")
    clip=SimpleNamespace(width=1440,height=2560,start_time=3650,settings={"look_name":"Gold line"})
    candidate=SimpleNamespace(topic="One | more? try")
    first=exports.publish(one,clip,candidate,source)
    assert first.name=="Podcast India - One more try - 01-00-50 - Gold line - 1440p.mp4"
    assert exports.publish(one,clip,candidate,source)==first
    source.unlink()
    source.write_bytes(b"v2")
    second=exports.publish(one,clip,candidate,source)
    assert second.name.endswith(" (2).mp4") and first.read_bytes()==b"v1"
    assert second.with_suffix(".srt").read_bytes()==b"captions"
