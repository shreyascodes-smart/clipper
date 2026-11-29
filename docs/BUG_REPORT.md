# Clippers — Prioritized Bug Report (Phase 1 Audit)

## CRITICAL (app non-functional end-to-end)
| # | Bug | Location | Status |
|---|-----|----------|--------|
| 1 | `crop_filter_for_reframing()` had **no return**; `caption_ass_path` misplaced; dead code → every render filter was `None` | `services/rendering.py` | ✅ FIXED (rewritten) |
| 2 | Upload path called `ingest_source()` which was **never imported** → NameError on all file uploads | `api/projects.py` | ✅ FIXED |
| 3 | `render_clip()` accepted `caption_segments`/`caption_style`/`progress_cb` but **ignored them** — captions never burned, no render progress | `services/rendering.py` | ✅ FIXED |

## HIGH (reliability / Phase 7)
| # | Bug | Location | Status |
|---|-----|----------|--------|
| 4 | `analysis.py` dispatched via `asyncio.create_task` → **competing/duplicate job processing** with the worker | `api/analysis.py` | ✅ FIXED (worker-only dispatch) |
| 5 | `clips.py` created a **local `JobManager()`**, shadowing the singleton used by the worker | `api/clips.py` | ✅ FIXED |
| 6 | Analysis ran blocking `transcribe()` + `face_positions()` on the event loop → **API froze during analysis** | `api/analysis.py` | ✅ FIXED (run_in_executor) |

## ARCHITECTURE (job dispatch unified — single worker processor)
- `api/projects.py`: uploads saved synchronously, INGEST job enqueued; **no duplicate `background_tasks` runner**.
- `app/worker.py`: `_handle_ingest` now the sole INGEST processor (handles uploaded-file paths and YouTube URLs).
- All routers enqueue jobs; the worker is the single executor.

## MEDIUM (UI — Phase 2/3, in progress)
- Dashboard placeholder.
- Clip editor persistence + undo history.
- Provider dashboard polish.

## Verified after fixes
- `crop_filter_for_reframing(1280,720,1080,1920,'center')` → `crop=404:720:438:0,scale=1080:1920:flags=lanczos`
- Caption ASS karaoke generation works with clip-relative timestamps.
- App imports cleanly; worker is sole dispatcher; no shadow JobManager.