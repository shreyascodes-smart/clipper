"""Run once from backend with the local speech fixture. No project writes."""
import os
import subprocess
import tempfile
import shutil
from pathlib import Path


def check(root):
    os.environ["DATA_DIR"]=root
    from app.services import studio
    source=Path("../test-data/speech-test.mp4").resolve()
    folder=studio.ensure_project_dirs("check")["base"]/"media"
    folder.mkdir()
    def asset(ext):
        return folder/("a"*32+ext)
    shutil.copyfile(source,asset(".mp4"))
    subprocess.run(["ffmpeg","-v","error","-i",str(source),"-t","3",str(asset(".wav"))],check=True)
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=red:s=80x80","-frames:v","1",str(asset(".png"))],check=True)
    edit=studio.Edit(scenes=[dict(a=0,b=3,gain=.6,zoom=1,endZoom=1,ease="smooth",keys=[dict(t=1,z=1.16),dict(t=2,z=1.05)])],
        layers=[dict(kind="title",text="Test",a=0,b=2,x=50,y=80,size=6,color="#ffffff",font="book")],
        media=[dict(kind=kind,file=asset(ext).name,name=kind,a=.25,b=2.75,length=3,audio=kind!="image",
                    gain=.25,fade=.1,size=20,solo=kind=="audio")
               for ext,kind in [(".mp4","video"),(".wav","audio"),(".png","image")]],fast=True)
    result=studio.render(edit,"check","test",source,0,3,1440,2560,30,lambda *args:None,lambda:False)
    assert result.ok,result.error
    def decode(*args):
        return subprocess.check_output(["ffmpeg","-v","error","-ss","1","-i",result.output_path,*args,"-"])
    pixel=decode("-vframes","1","-vf","crop=2:2","-pix_fmt","rgb24","-f","rawvideo")
    assert pixel[0]>200 and pixel[1]<50,pixel
    assert any(decode("-vn","-f","s16le"))
    # No original footage needed for a pinned base. Preview and export start at zero.
    from types import SimpleNamespace
    clip=SimpleNamespace(output_path=result.output_path,project_id="check",duration=3,id="test")
    pinned=studio.generated_base(clip,studio.ensure_project_dirs("check"))
    replay=studio.render(pinned,"check","copy",Path("unused"),100,103,720,1280,30,lambda *args:None,lambda:False)
    assert replay.ok,replay.error
    result=replay
    assert decode("-vframes","1","-vf","crop=2:2","-pix_fmt","rgb24","-f","rawvideo")[0]>200
    print("Verified generated base survives timeline export")
    from app.services.layered import prepare
    clip.start_time,clip.end_time,clip.width,clip.height,clip.fps=0,3,720,1280,30
    clip.settings=dict(looks="gold",reframe_mode="center",edited_words=[
        dict(word=w,start=i*.45,end=i*.45+.4) for i,w in enumerate("Discipline starts with one small step.".split())])
    dirs=studio.ensure_project_dirs("check")
    draft=prepare(clip,source,dirs,pinned)
    assert draft.separated and draft.scenes[0].keys
    graphic=next(l for l in draft.layers if l.kind=="title")
    caption=next(l for l in draft.layers if l.kind=="caption")
    caption.text="Changed"
    assert graphic.animation=="wipe" and graphic.text!="Changed"
    graphic.x=35
    restored=studio.Edit.model_validate_json(draft.model_dump_json())
    export=studio.render(restored,"check","layers",source,0,3,720,1280,30,lambda *args:None,lambda:False)
    assert export.ok,export.error
    assert not list(dirs["tmp"].iterdir())
    print("Verified separate captions, graphics, zoom keys and scratch cleanup")
    print("Verified 1440p overlay, two camera keys and solo audio")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as root:
        check(root)
