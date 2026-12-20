# Foundation progress

## Phase 0
Reproduced the completed-ingest stall at 0bf4f8e. See PROJECT_AUDIT.md and commit 8ffdaac.

## Phase 1 checkpoint
The upload route now streams input and passes export options to the worker. Analysis automatically ranks and queues distinct windows. The worker serializes dispatch, moves rendering off the event loop and reports stages. FFmpeg verifies temporary output by probe and full decode. The Analysis page lists results and exposes preview, editor, MP4, ZIP and SRT. The editor saves corrections per clip. Optional graphics and narration instructions are in SETUP_WINDOWS.md.

Verified on the configured laptop
- TestClient with disposable databases, paths containing spaces, cached multilingual base on CPU int8 and no cloud inference. The generated landscape test pattern with synthetic English narration produced three 1080x1920 H.264/AAC clips lasting 13.27, 14.57 and 14.00 seconds. Stream duration differences were under 27 ms. This does not establish perceptual sync.
- HyperFrames rendered 60 frames. Repeating with 720x1280 and title enabled yielded three successful MP4 downloads. A decoded frame showed both title and caption. OpenCV 5 was missing the cascade. The 4.12 detector loaded successfully for this run.
- The existing 15-second speech sample produced two MP4s. ZIP and SRT response checks passed. No minimum number of clips is forced for short input.
- narrate.py produced local WAV (1.77 seconds) and Edge MP3 (1.94 seconds). No speaker audio replaced.
- Vite production build passed and the live /api/projects proxy returned an empty list from a disposable database. The Windows launcher itself and fresh dependency install are unverified. The local venv inherits system packages.
- Four pre-existing DOWNLOADING rows were observed in the real database. Startup marks interrupted input jobs failed for explicit retry. Other interrupted stages are requeued. Recovery, retry, cancellation and duplicate suppression still need fault-injection tests. Active encoding cannot yet be interrupted reliably.

Next verify the full browser workflow and caption correction round trip on authorized real speech. Only generated speech and the short fixture were used. No verified long-form interview, multilingual, multi-speaker, portrait, alternate format, silent, invalid or online ingestion matrix yet. Real face movement, precise caption alignment, GPU inference and ranking quality are unverified. See ROADMAP.md. Phase 1 is open.
