import os,tempfile,time,sys
from pathlib import Path
scratch=tempfile.TemporaryDirectory(prefix="Clip test ",ignore_cleanup_errors=True)
os.environ.update(DATA_DIR=scratch.name,WHISPER_DEVICE="cpu",WHISPER_COMPUTE_TYPE="int8",HF_HUB_OFFLINE="1")
from fastapi.testclient import TestClient
from app.main import app
with TestClient(app) as c:
    src=Path(sys.argv[1] if len(sys.argv)>1 else "../test-data/speech-test.mp4")
    smooth = os.environ.get("TEST_SMOOTH") == "1"
    r=c.post("/api/projects",data={"name":"Smoke","resolution":"720","intro":"true","finish":"smooth" if smooth else "motion","focus":"discipline","count":"1","style":"impact","preference":"challenge"},files={"file":("speech sample.mp4",src.read_bytes())})
    print("CHECK",r.text[:250],os.environ["DATA_DIR"])
    pid=r.json()["id"]
    last=None
    for i in range(600 if smooth else 180):
        time.sleep(1)
        jobs=c.get("/api/jobs?project_id="+pid).json()
        state=[(j["type"],j["status"],j["error"]) for j in jobs]
        if state!=last: print("CHECK",str(state)[:500],flush=True)
        last=state
        if any(j["error"] for j in jobs):break
        if len(jobs)>=3 and all(j["status"]=="COMPLETED" for j in jobs):break
    clips=c.get("/api/clips?project_id="+pid).json()
    assert clips and all(x["status"]=="rendered" for x in clips),last
    pick=c.get(f"/api/projects/{pid}/candidates").json()[0]
    assert "Reference fit" in pick["factor_scores"]
    assert all(line in pick["transcript_excerpt"] for line in pick["alternate_hooks"])
    if pick["alternate_hooks"]:
        revised=c.patch(f"/api/projects/{pid}/candidates/{pick['id']}",json={"title":pick["alternate_hooks"][0]}).json()
        assert revised["title"]==pick["alternate_hooks"][0] and revised["hook"]==pick["hook"]
    if os.environ.get("TEST_CONTEXT") == "1":
        assert "Topic match" in c.get(f"/api/projects/{pid}/candidates").json()[0]["factor_scores"]
    assert clips[0]["fps"] == (60 if smooth else 30)
    assert c.get(f"/api/projects/{pid}/downloads").content.startswith(b"PK")
    for clip in clips:
        output=Path(clip["output_path"])
        assert output.parent.name=="Smoke" and output.parent.parent.name=="exports"
        assert output.name.startswith("Smoke - ") and output.with_suffix(".srt").is_file()
        assert b"-->" in c.get(f"/api/data/projects/{pid}/clips/{clip['id']}.srt").content
        download=c.get(f"/api/data/projects/{pid}/clips/{clip['id']}.mp4")
        assert download.status_code==200 and download.content[4:8]==b"ftyp"
        from urllib.parse import unquote
        assert output.name in unquote(download.headers["content-disposition"])
        print("CHECK download",len(download.content))
        endpoint=f"/api/clips/{clip['id']}/studio"
        original=c.get(endpoint).json()["edit"]
        layered=c.get(endpoint+"?layers=true").json()["edit"]
        assert layered["separated"] and layered["generated"]!=original["generated"]
        assert any(l["kind"]=="caption" for l in layered["layers"])
        title=next(l for l in layered["layers"] if l["kind"]=="title")
        title["text"]="New headline"
        assert c.put(endpoint,json=layered).is_success
        assert c.get(endpoint+"?layers=true").json()["edit"]==layered
        assert c.get(endpoint).json()["edit"]==original
        print("CHECK independent timeline round trip")
scratch.cleanup()
