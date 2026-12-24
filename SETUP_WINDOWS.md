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


## Using Phase 1
Open New Project, name it and drop a video or paste an authorized YouTube link. Target seconds uses a 20% tolerance so the ranker can keep sentence endings. Leave it blank for automatic selection. Short inputs may yield fewer clips. A silent input is rejected because the ranker needs speech. The original footage stays intact.

Choose Hindi / Hinglish and the small multilingual model for mixed speech. The default base model favors speed. Review proper nouns, numbers and code switching manually. Automatic detection may choose the wrong script. The Settings page saves your preferred model for this browser.

The analysis page polls actual stages. Its percentages are stage milestones, with measured elapsed audio during transcription. Stream download ETA appears when yt-dlp supplies one. The job log lists persisted job states. Clearing it hides completed entries locally. Cancelling an encode stops FFmpeg. Other stages stop at their next safe checkpoint. After restart, retry interrupted input explicitly. Other interrupted jobs requeue automatically.

Use Edit clip to fix words or edit as text. Changing word count redistributes timing. Save or render before leaving the editor. Re-render to apply captions, blur, tracking and narration. Audio is mixed only when selected. Previewing Edge voices submits the typed script to the online service. Windows speech stays offline. Narration extending past the clip is trimmed.

To run the offline acceptance checks with a short Hindi or Hinglish speech file, use .venv/Scripts/python backend/acceptance.py "D:/media/voice sample.webm". Cache the model first. Each run uses its own temporary directory.

## Timeline editor

Choose Edit clip. The first visit prepares a cached source preview and waveform. Click the ruler to seek. Space plays or pauses, arrow keys step one frame and S splits at the playhead. Drag the ends of video blocks inward to trim. Select a scene to move, duplicate or delete it, set its volume and adjust the start and end zoom. Merge joins consecutive source ranges. Audio stays linked to each scene.

Choose a caption in the transcript or timeline. Drag text in the preview to position it. Drag a text block to retime it or pull either edge to resize it. Add a title for an independent layer. Use Enter to break long lines and check the edges of the preview. Import a TTF or OTF up to 12 MB for the current project. Save style stores a reusable text style in this browser.

Ctrl+Z and Ctrl+Y undo and redo during the editing session. Drafts autosave locally. Wait for Saved before closing. Export copy renders a new version from the source, keeping the existing MP4. The timeline uses source audio, manually chosen framing and its own layers. For automatic tracking, background effects and narration, use Automatic effects & narration on the original clip.

## Optional NVIDIA acceleration and editing presets

For GPU portrait masks on this Windows setup, install the GPU dependencies listed below and run `.venv/Scripts/python -m pip install --no-deps --target .venv/ortgpu onnxruntime-gpu==1.24.4` from the repository root. This isolates the GPU wheel from Whisper's CPU package. Restart the app. Look for the portrait backend in the server log after a depth render. The worker accepts one or two simultaneous renders via MAX_CONCURRENT_RENDERS. Set it to 1 on low-memory machines.

Choose caption placement, font and frame rate under Typography & motion. Centered and lower captions group words at pauses and apply light display-only cleanup. Saved transcript words and SRT remain unchanged. Behind only shows occasional selected words. Preset captions use the existing style settings. Fast 60 fps blends adjacent frames with scene-change detection. Motion-compensated 60 fps estimates movement and takes significantly longer. Both use CPU filters before NVENC on supported GPUs.

### Cinematic assets

Run `.venv/Scripts/python backend/setup_cinema.py` from the project root to cache MODNet from Hugging Face and effects from Freesound. If uv is installed it also fetches the pinned Earshot renderer from GitHub to synthesize a bass hit. No project footage or transcripts are uploaded. Restart the launcher after setup.

Choose Serif, Bold, Outline or Off for behind-speaker text. Camera movement is independent. The editor accepts one exact spoken word to override automatic accents. Captions must be enabled for depth titles. If the mask is unreliable or the model is missing, ordinary captions remain. Review the rendered clip for hair edges and fast movement. Speaker estimates speaking turns from mouth movement. Duet stacks two subjects only on portrait output with enough two-face detections. Use these modes for a stable two-person camera angle.

Choose Cinematic for a 96 BPM underscore and timed effects ducked under dialogue. Cinematic with original audio skips the mix. Both use only the source video.

[Deep Whoosh #1 by Kinoton](https://freesound.org/people/Kinoton/sounds/351256/) is [CC0](https://creativecommons.org/publicdomain/zero/1.0/) per [Openverse](https://api.openverse.org/v1/audio/eab8a6e2-0ac8-4615-9e0d-ebde30523783/). [Earshot](https://github.com/Leonxlnx/earshot) supplies the synthesized impact. Assets stay out of Git.

For interviews, choose Podcast under Editing style. It favors direct questions followed by related responses, and can return standalone moments. Speaker changes are inferred. Review the transcript before publishing a quote. Editorial uses a rounded inset on vertical exports with animated serif and sans-serif captions. The caption text comes from the saved words. For ordinary full-height vertical framing, choose Punchline with Natural instead. The Analysis page can apply these choices to an existing transcript.

For local contextual ranking, run this once from the repository root after installing backend requirements.

    .venv\Scripts\python -c "from huggingface_hub import snapshot_download; snapshot_download('Xenova/paraphrase-multilingual-MiniLM-L12-v2', allow_patterns=['tokenizer.json','onnx/model_quantized.onnx'])"

The app loads cached weights only. Missing weights trigger rules-only ranking. Enter a topic in New Project or Analysis to steer semantic matching. Use the separate count, duration and style controls for constraints. Scores are editorial estimates. Kinetic emphasis applies to Punchline and Story captions. Smooth uses CPU motion interpolation and may be slow or show artifacts. Natural applies mild sharpening and color adjustment without interpolation.

For a compatible NVIDIA card and driver, run `.venv\Scripts\python.exe -m pip install -r backend/requirements-gpu.txt` from the repository root, then restart the launcher. The optional libraries are large. Choose automatic device selection, Fast model and Fast decoding for throughput. If a saved preference selects medium, switch the model back to Fast. The first use may need to download model weights. Automatic mode can fall back to CPU.

Leave target seconds empty for preset durations. Punchline targets 9-19 seconds with gold emphasis. Story targets 30-60 seconds with white phrases. On Analysis, recut a completed transcript to create additional clips without replacing the original exports. The theme toggle saves the preference in this browser.
