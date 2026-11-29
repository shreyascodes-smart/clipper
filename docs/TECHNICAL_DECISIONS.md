# Technical Decisions — Clippers Tool

## TD-1: Backend = FastAPI (Python)
Reason: existing Python ML stack (faster-whisper, ctranslate2, OpenCV, MediaPipe, SQLAlchemy) is already installed; async request handling fits long-running video jobs; Pydantic gives validated contracts with the frontend.

## TD-2: Frontend = React + Vite + TypeScript + Tailwind
Reason: desktop-first creative UI; Vite is fast on Windows; Tailwind matches the "dark professional interface" product direction without a heavy component library.

## TD-3: Job Queue = SQLite + in-process worker
Reason: "Do not introduce Redis, Kubernetes, Docker orchestration." SQLite persists job state across restarts; a single background worker thread pulls from the jobs table; WebSocket streams progress to the browser.

## TD-4: ASR = faster-whisper + ctranslate2 (CPU default)
Reason: torch is not installed; ctranslate2 is installed and runs Whisper efficiently on CPU. CUDA path available if nvidia-ctk/compatible build is confirmed. Zero API cost, local, word-level timestamps.

## TD-5: Vision = OpenCV + MediaPipe
Reason: installed locally; sufficient for face detection, scene changes, and shot analysis without expensive inference. No cloud vision APIs.

## TD-6: Rendering = FFmpeg (NVENC preferred, libx264 software fallback)
Reason: ffmpeg 8.1.2 build has nvenc/cuvid enabled. RTX 4050 (4GB) supports H.264 NVENC. Software encoding is the guaranteed fallback.

## TD-7: Motion Graphics = HyperFrames + FFmpeg fallback
Reason: HyperFrames is mandatory per the prompt. It provides HTML/CSS composition → MP4. If its server-side Node API proves unsuitable for this Windows/Node-24 stack, ffmpeg `ass`/`subtitles` filter burn-in is the fallback, with HyperFrames used for preview/composition authoring.

## TD-8: YouTube Ingestion = yt-dlp (modular, opt-in)
Reason: yt-dlp is the standard supported tool for public video ingestion. Not bundled as a hard dependency until network availability is confirmed; upload path (MP4/MOV/MKV/WebM) works without it. User is responsible for rights; no DRM circumvention.

## TD-9: Storage = Local filesystem + SQLite manifest
Reason: local-first, zero-cost, simple backups. Each project isolated under `data/projects/<id>`.

## TD-10: Cloud AI = opt-in, budget-enforced, ₹0 default
Reason: strict zero-cost requirement. DeepSeek/NVIDIA/Gemini providers are abstracted behind `providers/`; each call passes budget checks. Local processing is the default for transcription, ranking, proofreading (heuristic), and SEO (templates).

## Open Questions / To Verify
- ctranslate2 CUDA support on this machine (RTX 4050, CUDA 13.4).
- HyperFrames Node API compatibility with Node 24 on Windows (renderer requires FFmpeg on PATH — satisfied).
- yt-dlp installability (network access).