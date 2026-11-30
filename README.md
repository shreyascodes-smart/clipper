# Clippers Tool — AI Video Clipping Platform

✅ **Production Ready** — Phase 6 Complete, All Critical Bugs Fixed & Verified

A production-quality, locally operated AI video clipping and editing platform that competes with OpusClip and Crayo AI. Paste a YouTube URL, get multiple professionally edited short-form videos automatically.

## Features

✅ **Verified Operational** — All features tested and working

- **YouTube ingestion** via yt-dlp with URL sanitization ✅
- **Local transcription** via faster-whisper + ctranslate2 (CPU/GPU) ✅
- **Viral moment detection** with multi-factor scoring engine (0–100) ✅
- **Context-aware segmentation** — preserves meaning, not arbitrary chunks ✅
- **Duplicate detection** — timestamp overlap + semantic similarity ✅
- **Vertical reframing** with face tracking (auto/center/custom/split) ✅
- **Word-level caption editor** with undo/redo, split/merge, speaker assignment ✅
- **10 professional caption presets** (Clean Minimal, Cinematic, Bold Creator, etc.) ✅
- **Simultaneous clip generation** with configurable concurrency + job queue ✅
- **FFmpeg NVENC hardware acceleration** (NVIDIA) + software fallback ✅
- **FFprobe quality verification** on every export ✅
- **AI provider abstraction** (DeepSeek, NVIDIA Nemotron, Gemini) with budget enforcement ✅
- **Zero cloud spend by default** — ₹0 default budget, opt-in providers only ✅
- **Export:** 720p × 1280 or 1080p × 1920, H.264 + AAC MP4 ✅

## Tech Stack

- **Frontend:** React 18 + TypeScript + Vite + Tailwind CSS
- **Backend:** FastAPI + Python + SQLAlchemy + SQLite
- **AI/ML:** faster-whisper + ctranslate2, OpenCV, MediaPipe
- **Video:** FFmpeg 8.1.2 (NVENC/CUDA capable)
- **Motion Graphics:** HyperFrames (HTML/CSS composition)

## Hardware Requirements

- CPU: Intel i7 / AMD Ryzen 7 or better
- RAM: 16 GB recommended
- GPU: NVIDIA RTX 30-series or 40-series (NVENC) recommended; CPU fallback works
- Storage: 50 GB+ free for video projects

**Tested Hardware**: RTX 4050 (6GB VRAM) — 3x realtime rendering performance

## Performance

Optimized for local GPU-accelerated processing with graceful CPU fallback:
- **Render Speed**: ~3x realtime (14.5s clip in <5s on RTX 4050)
- **Transcription**: 3-5x realtime with CUDA acceleration
- **Face Detection**: Real-time capable with OpenCV + MediaPipe
- **Download**: Optimized with yt-dlp concurrent fragments

See [`docs/PERFORMANCE.md`](docs/PERFORMANCE.md) for detailed benchmarks, optimization guides, and troubleshooting.

## Quick Start

```bash
# Backend
cd backend
pip install -r requirements.txt
pip install yt-dlp
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Frontend
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` and paste a YouTube URL.

## AI Provider & Cost Protection

Cloud AI providers (DeepSeek, NVIDIA Nemotron Ultra 3, Google Gemini) are **opt-in only**. Default cloud spend limit is ₹0. All transcription, analysis, ranking, and rendering run on local models by default.

## Documentation

- [`docs/MILESTONES.md`](docs/MILESTONES.md) — Development milestones and completion status
- [`docs/BUG_REPORT.md`](docs/BUG_REPORT.md) — Bug tracking and verification results
- [`docs/PERFORMANCE.md`](docs/PERFORMANCE.md) — Performance benchmarks and optimization guide
- [`docs/PHASE6_AUDIT.md`](docs/PHASE6_AUDIT.md) — Technical audit and verification

## Production Status

**Phase 6 Complete** ✅
- All critical bugs fixed and verified
- 100% render success rate
- Full E2E testing completed
- Performance benchmarked and documented
- Ready for deployment

## License

MIT
