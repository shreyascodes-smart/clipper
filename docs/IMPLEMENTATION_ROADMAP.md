# Implementation Roadmap — Clippers Tool

## Milestone 0 — Environment & Docs (DONE)
- Environment audit, project scaffold, 4 architecture docs, REA + HyperFrames installation/verification.

## Milestone 1 — Backend Core & Job Queue
- FastAPI app, SQLAlchemy models (Project, Job, Clip, Candidate, Manifest), SQLite DB.
- Job manager with status machine, persistent queue, concurrency control, cancellation, retry.
- API: projects CRUD, job status, progress WebSocket, settings/providers config.

## Milestone 2 — Ingestion & Transcription
- YouTube URL validation + yt-dlp download (modular); file upload (MP4/MOV/MKV/WebM).
- FFmpeg probe → metadata; audio extraction to 16 kHz WAV.
- faster-whisper transcription → word-level timestamps + VAD segments.
- End-to-end test: import a short video → transcript with timestamps.

## Milestone 3 — Analysis, Segmentation & Ranking
- Sentence/paragraph segmentation from Whisper words.
- Lightweight visual analysis: scene changes (OpenCV), face detection (OpenCV/MediaPipe).
- Candidate moment generation with context preservation (beginning/statement/explanation/payoff).
- Multi-factor scoring engine (0–100), configurable weights; duplicate/overlap detection.
- API: analyze project, list ranked candidates.

## Milestone 4 — Clip Generation & Rendering
- Reframing: face-tracked vertical crop (9:16), smooth crop path, presets (auto/center/face/custom).
- Render ≥3 clips concurrently with configurable concurrency; per-clip temp dirs; unique names.
- FFmpeg encode: 1080×1920 / 720×1280, H.264 + AAC, bitrate presets.
- FFprobe quality check: resolution, codec, duration, A/V sync, integrity.

## Milestone 5 — Captions & Motion Graphics (HyperFrames)
- Word-level caption editor: split/merge/delete, timing edits, speaker assignment, highlight.
- Caption presets (Clean Minimal, Cinematic, Modern Podcast, Bold Creator, High-Contrast, Editorial, Documentary, Dynamic Word Pop, Minimal White, Premium Motion Typography).
- HyperFrames composition for animated captions/lower thirds; ffmpeg subtitles fallback.
- Preview refresh on edit; undo/redo history.

## Milestone 6 — Editor UI
- React pages: Dashboard, New Project, Analysis, Ranked Moments, Clip Generation, Clip Editor (preview, timeline, transcript panel, caption settings, crop, audio, export), Export Center, Project Library, Settings, AI Provider & Usage Dashboard.
- Keyboard shortcuts, autosave, preview.

## Milestone 7 — SEO Metadata & Export
- Title/description/hashtags/CTA generation (local templates; optional LLM).
- Instagram Reels / YouTube Shorts presets; MP4 export; download.

## Milestone 8 — Testing & Polish
- Unit + integration + rendering tests with a generated sample video.
- Full acceptance scenario (import → transcribe → analyze → rank → select 3+ → generate → edit caption + typography + motion graphic + framing → preview → export 1080p → FFprobe verify → repeat 720p).
- Performance tuning: concurrency defaults, proxy previews, model load/unload.

## Acceptance Criteria (Definition of Done)
- App starts with one command sequence (backend + frontend).
- End-to-end workflow works on a local sample video.
- Three clips can be generated simultaneously from one analysis.
- Exported MP4 passes FFprobe verification at 720p and 1080p.
- Cloud AI spend default = ₹0 with opt-in providers and budget enforcement.