"""Offline integration checks with a speech fixture and disposable SQLite."""
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

root = Path(tempfile.mkdtemp(prefix="Clip acceptance "))
os.environ.update(DATA_DIR=str(root), WHISPER_DEVICE="cpu", WHISPER_COMPUTE_TYPE="int8", HF_HUB_OFFLINE="1")
from fastapi.testclient import TestClient
from app.main import app

def wait_job(job, expected="COMPLETED", timeout=120):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        row=c.get("/api/jobs/"+job).json()
        if row["status"] in ("FAILED","COMPLETED","CANCELLED",expected):
            assert row["status"]==expected,row
            return row
        time.sleep(.5)
    raise TimeoutError(job)

def upload(name,data,**params):
    response=c.post("/api/projects", data={"name":name,**params},files={"file":(name,data)})
    assert response.is_success,response.text
    return response.json()

src=Path(sys.argv[1])
silent=root/"silent.mov"
subprocess.run(["ffmpeg","-v","error","-i",str(src),"-an","-t","2","-c:v","libx264",str(silent)],check=True)
with TestClient(app) as c:
    bad=upload("bad.mp4",b"broken")
    assert "Cannot read" in wait_job(bad["job_id"],"FAILED")["error"]
    assert c.post("/api/jobs/"+bad["job_id"]+"/retry").is_success
    wait_job(bad["job_id"],"FAILED")
    empty=upload(silent.name,silent.read_bytes())
    assert "audio" in wait_job(empty["job_id"],"FAILED")["error"]
    print("PASS invalid, retry and silent rejection",flush=True)
    project=upload(src.name,src.read_bytes(),language="hi",resolution=720,count=1)
    pid=project["id"]
    wait_job(project["job_id"])
    base="/api/projects/"+pid
    jid=c.post(base+"/analyze").json()["job_id"]
    wait_job(jid)
    assert c.post(base+"/analyze").json()["job_id"]==jid
    jobs=c.get("/api/jobs?project_id="+pid).json()
    assert len(jobs)==3,jobs
    render=next(j for j in jobs if j["type"]=="RENDER_CLIP")
    wait_job(render["id"])
    clip="/api/clips/"+render["result"]["clip_id"]
    words=c.get("/api/data/projects/"+pid+"/transcripts/words.json").json()["words"]
    item=c.get(clip).json()
    words=[w for w in words if item["start_time"]<=w["start"]<item["end_time"]]
    assert words and any("\u0900"<=char<="\u097f" for w in words for char in w["word"])
    print("PASS dedup and Devanagari transcription",len(words),flush=True)
    words[0]["word"]="Corrected"
    voice=c.post(clip+"/narration",json={"text":"A short introduction."})
    assert voice.is_success,voice.text
    settings={"edited_words":words,"highlight":"#ff5533","reframe_mode":"blur","narration":voice.json()["file"],"voiceOffset":0.2}
    assert c.patch(clip,json={"settings":settings}).is_success
    assert c.get(clip).json()["settings"]==settings
    rid=c.post(clip+"/rerender").json()["job_id"]
    assert c.post(clip+"/rerender").status_code==409
    wait_job(rid)
    path=Path(c.get(clip).json()["output_path"])
    assert "Corrected" in path.with_suffix(".srt").read_text(encoding="utf8")
    assert "Corrected" in (path.parents[1]/"tmp"/(path.stem+".ass")).read_text(encoding="utf8")
    print("PASS edits, local narration, blur and rerender",path,flush=True)
    rid=c.post(clip+"/rerender").json()["job_id"]
    wait_job(rid,"RENDERING")
    assert c.post("/api/jobs/"+rid+"/cancel").is_success
    wait_job(rid,"CANCELLED")
with sqlite3.connect(root/"clippers.db") as db:
    db.execute("update jobs set status='RENDERING' where id=?",(rid,))
with TestClient(app) as c:
    wait_job(rid)
    assert c.get(clip).json()["status"]=="rendered"
    print("PASS cancellation and restart recovery")
