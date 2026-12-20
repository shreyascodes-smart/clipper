# Clipper audit
Baseline 0bf4f8e on Windows. The README overstates readiness. React/Vite proxies /api to FastAPI. SQLite stores jobs and metadata. A lifespan worker invokes FFprobe, faster-whisper, OpenCV and FFmpeg. Files are served under /api/data.

A multipart speech-test.mp4 upload in a fresh TestClient database reached INGEST COMPLETED and stopped. NewProject navigates to Analysis, which only polls. Neither ingestion nor the page starts analysis or batch creation. The historical save_upload import and MP4 temp extension are already fixed.

Priority repairs
1. Await dispatch before selecting another queued row. Detached tasks can select the same row repeatedly. Blocking render calls and unawaited progress coroutines prevent live feedback.
2. Chain analysis and batch creation. The 15 second minimum rejects short speech. Overlap is permitted for dissimilar text. Explanations are empty.
3. Load timed words during render. Batch settings omit captions. CUDA surfaces conflict with CPU subtitle filters. Verify decoding before replacing a good export.
4. Bound upload memory, validate missing streams and support interrupted work. Restrict static data exposure before any network deployment.

Hardware is an i7-13700HX with 16 GB RAM and RTX 4050 Laptop 6 GB. Start with one job, multilingual base and CPU int8 fallback. Installed Python 3.14 uses SQLAlchemy 2.1.9 versus manifest 2.0.36. Edge TTS and yt-dlp are missing from requirements. HyperFrames is declared but absent from the render path. Existing dev scripts are manual checks. Full page, provider and media matrix verification remains open.
