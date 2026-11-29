# Project Architecture — Clippers Tool (AI Video Clipping Platform)

## 1. Stack Summary
| Layer | Technology | Reason |
|---|---|---|
| Frontend | React 18 + TypeScript + Vite + Tailwind CSS | Desktop-first premium UI, fast HMR |
| Backend | Python FastAPI + Pydantic + Uvicorn | Async-friendly, OpenAPI, strong typing |
| Job Queue | SQLite + in-process worker thread | Zero-extra-dependency, survives restarts |
| DB / Metadata | SQLAlchemy 2.0 async + SQLite | Local-first project/job/clip storage |
| Video I/O | FFmpeg 8.1.2 + FFprobe (NVENC/CUDA) | Transcode, crop, scale, burn captions, verify |
| ASR | faster-whisper + ctranslate2 (CPU default) | Local, word-level timestamps, zero API cost |
| Vision | OpenCV + MediaPipe | Face detection, scene/shot analysis (local) |
| Motion Graphics | HyperFrames (HTML/CSS → MP4) + FFmpeg fallback | Caption animations, lower thirds, typography |
| YouTube Ingestion | yt-dlp (modular, opt-in) | Public-video ingestion; user responsible for rights |
| Storage | Local filesystem under `data\projects\{id}` | Source, audio, transcripts, clips, thumbnails, manifests |

## 2. Directory Layout
```
D:\clippers tool\
├── docs/                  # architecture & audit documents
├── backend/               # FastAPI application
│   ├── app/
│   │   ├── main.py        # app factory, routers, lifespan (worker start/stop)
│   │   ├── api/           # REST routers (projects, jobs, analysis, clips, editor, export, settings, providers)
│   │   ├── core/          # config, logging, db session, security
│   │   ├── db/            # SQLAlchemy models, Base
│   │   ├── services/      # ingestion, transcription, vision, segmentation, ranking, reframing, rendering, quality_control, providers, storage
│   │   ├── jobs/          # job manager, status enum, persistent queue
│   │   └── schemas/       # Pydantic request/response schemas
│   ├── worker.py
│   ├── requirements.txt
│   └── .env               # local secrets (gitignored)
├── frontend/              # Vite + React + TS
│   ├── src/pages/         # 10 pages (Dashboard ... Provider Dashboard)
│   ├── src/components/    # VideoPreview, Timeline, TranscriptEditor, ...
│   ├── src/lib/           # API client, WebSocket progress, utils
│   ├── index.html, package.json, tailwind.config.js, vite.config.ts
├── data/                  # runtime data (gitignored)
│   └── projects/{project_id}/
│       ├── source/ audio/ transcripts/ candidates/ thumbnails/ previews/
│       ├── clips/ hyperframes/ metadata/ renders/ manifest.json
├── tests/                 # pytest suite
├── node_modules/          # rea-agents, hyperframes (dev tooling)
├── rea/ hyperframes/      # cloned research repos
├── package.json           # root dev tooling
└── .gitignore
```

## 3. Module Boundaries
`ingestion` (URL validation, yt-dlp, upload, probe) → `preprocessing` (audio extraction, proxies) → `transcription` (faster-whisper, word alignment, VAD) → `diarization` (speaker change segmentation) → `vision` (face detection, scene change) → `segmentation` (candidate generation) → `ranking` (0–100 scoring, weights, duplicate detection) → `reframing` (face-tracked vertical crop) → `captioning` (per-word timing) → `composition` (HyperFrames / ffmpeg fallback) → `rendering` (FFmpeg 9:16 encodes) → `quality_control` (FFprobe verification) → `metadata` (SEO) → `providers` (AI abstraction, budgets) → `jobs` (status machine, concurrency) → `storage` (atomic ops, manifest) → `api` (REST + WS progress) → `frontend`.

## 4. Job Status Machine
QUEUED → DOWNLOADING → PREPROCESSING → TRANSCRIBING → ANALYZING → RANKING → GENERATING → RENDERING → QUALITY_CHECK → COMPLETED / FAILED / CANCELLED

## 5. Concurrency Model
Analysis: single worker (ASR bottleneck). Rendering: configurable concurrency (default 1–2 based on RAM/GPU), separate from analysis. No two heavy AI models simultaneously unless resources allow. CPU/RAM/GPU monitored per job.

## 6. Security & Cost
Cloud AI opt-in only; default spend limit ₹0. Keys in `.env` only; never in frontend/logs. Per-provider daily/monthly budgets with kill switches. No unverified proxies or shared credentials.

## 7. REA & HyperFrames Integration
- REA (morluto/rea): dev tooling for competitive research (OpusClip/Crayo mapping). Not part of runtime.
- HyperFrames (heygen-com/hyperframes): npm dependency; caption/motion-graphics composition layer. FFmpeg `subtitles`/`ass` filter is fallback renderer if HyperFrames' Node API is unsuitable server-side on Windows.