# Windows setup
On the configured laptop double-click Start-Clipper.cmd in D:\clippers tool. Keep the terminal open. Vite opens http://127.0.0.1:5173 and proxies /api to port 8000. Use only one instance. Choose New Project and select a spoken video. Outputs are under data\projects\<id>\clips.

For a new installation use Node 22+ compatible with package.json dependencies, uv, Python and FFmpeg with FFprobe and libass. From the repository root run

```powershell
uv venv .venv --python 3.14
uv pip install -r backend/requirements.txt
npm.cmd install
npm.cmd --prefix frontend install
./Build-Title.ps1
./Start-Clipper.cmd
```

Adjust DATA_DIR in backend/.env for another machine. Create the directory before launch. Preserve existing settings. The first base model download requires internet. CPU int8 works with the cached multilingual model. The title is optional. Its HTML uses local GSAP and the installed HyperFrames CLI (Apache-2.0 project, https://github.com/heygen-com/hyperframes). Rebuild after changing graphics/index.html.

Local voice preview uses .venv\Scripts\python narrate.py "My narration". Add --online --voice en-US-AriaNeural --rate 5 --pitch 2 --volume 90 to send that text to Edge. Files go to data. Pitch applies to Edge only. No source audio is overwritten.

For a focused test after building the title, run .venv\Scripts\python backend/smoke.py "C:\path to\speech.mp4" with a cached base model. It uses temporary storage and offline CPU inference.
