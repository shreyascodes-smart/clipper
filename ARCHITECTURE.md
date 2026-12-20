# Local pipeline
The React NewProject form sends multipart input and export options through Vite to FastAPI. The project route streams to disk and stores a job in SQLite. The lifespan worker serializes work to limit memory. INGEST probes media, ANALYZE runs faster-whisper and scores sentence windows, then batch creation commits clips and render jobs together. Ranking uses textual cues, pacing and face presence. It does not predict views.

Each RENDER_CLIP runs FFmpeg on a thread, reports stage milestones to SQLite, burns ASS, optionally composites a cached HyperFrames title and verifies the temporary MP4 before replacing the output. Projects live under DATA_DIR/projects. The Analysis page polls jobs and displays clips. Downloads use local assets and a temporary ZIP. Clip settings override the project transcript for corrected words.

The API serves DATA_DIR directly. Use loopback only. Edge speech is a separate explicit command. No provider is required by the worker.
