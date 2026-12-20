# Local pipeline
The React NewProject form sends multipart input and export options through Vite to FastAPI. The project route streams to disk and stores a job in SQLite. The lifespan worker serializes work to limit memory. INGEST probes media, ANALYZE runs faster-whisper and scores sentence windows, then batch creation commits clips and render jobs together. Ranking uses textual cues, pacing and face presence. It does not predict views.

Each RENDER_CLIP runs FFmpeg on a thread, reports stage milestones to SQLite, burns ASS, optionally composites a cached HyperFrames title and verifies the temporary MP4 before replacing the output. Projects live under DATA_DIR/projects. The Analysis page polls jobs and displays clips. Downloads use local assets and a temporary ZIP. Clip settings override the project transcript for corrected words.

The API serves local project assets. Use loopback only. Edge speech is a separate explicit command. No provider is required by the worker.


## Foundation updates
FastAPI serves the projects subtree under /api/data/projects. Loopback is the intended deployment. A single worker serializes SQLite jobs. Batches and re-renders acquire SQLite write transactions before checking for duplicates. Transcription caches are keyed by source size and modification time, language, model and processing revision. Word energy comes from the mono PCM signal. The ranking combines that signal with punctuation, pauses, lexical cues, timing and sampled faces. Face presence is a visual heuristic. It cannot identify the active speaker.

Encoding uses software filters, NVENC when available, and libx264 fallback. The worker releases FFmpeg on render cancellation. QC checks H.264, AAC, dimensions, length, stream duration differences and a full decode. SRT is published after successful rendering. Offline speech uses Windows SAPI through pyttsx3. Online speech is explicit. Narration identifiers are restricted to generated filenames within the project.

The core has no LLM dependency. Provider requests require explicit enablement, an owner-verified provider/model pair and positive request limits. An allowlist cannot independently prove an account has free quota. Leave cloud inference disabled. With 6 GB VRAM and 16 GB system memory, avoid loading an additional local LLM alongside Whisper and encoding. Ollama and llama.cpp remain optional future evaluations.
