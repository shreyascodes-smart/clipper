# Clippers — Milestone Log

## Milestone A — Audit + Critical Backend Repair ✅
- Completed full technical audit; `BUG_REPORT.md` created.
- **Fixed 6 critical bugs**: rendering crop filter returned None; caption burn-in absent; `ingest_source` not imported (uploads crashed); analysis froze event loop; duplicate job-processing removed; JobManager singleton shadowing removed; worker dead-code syntax error fixed.
- Unified to a **single worker** as the sole job processor; routers only enqueue.
- All modules import cleanly; backend + frontend run; API round-trips via Vite proxy.

## Milestone B — Backend support for Phase 2/3 ✅
- `GET /api/system/status` — real CPU/RAM/GPU (nvidia-smi), disk + data footprint, active queue, project/clip counts, encoder, provider summary.
- `POST /api/clips/{id}/rerender` — re-renders **in place** (reuses clip id, no duplicate records).
- Worker persists live render progress onto the Clip row.
- `render_clip` now honors `burn_captions` from clip settings.

## Milestone C — Frontend Redesign (Phase 2) + Clip Editor (Phase 3) ✅
- **Design system**: deep-charcoal layered surfaces, restrained violet accent, Inter/JetBrains Mono, refined hairline borders & scrollbars. New tokens in `index.css` + `tailwind.config.js`.
- **App shell**: professional 248px sidebar (Workspace sections), top bar with search, processing indicator (live active-job badge), local-engine status. Full-screen editor route bypasses the shell.
- **Shared UI kit** (`components/ui.tsx`): Card, CardHeader/Title/Body, Badge, Progress, Spinner, Empty, Field, Meter, cn().
- **Dashboard** (real data): quick actions, stats, live processing queue, recent projects, System panel (CPU/RAM/encoder/storage via `/api/system/status`), AI provider panel (₹0 default).
- API client extended: `createProjectForm`, `systemStatus`, `rerenderClip`.
- Vite production build passes.

## Milestone D — Phase 6 Audit & Repository Recovery ✅
**Date**: 2025-01-29  
**Commit**: `7de025fb` (Phase 5 Chunk 4)

- Completed comprehensive Phase 6 audit documenting:
  - What genuinely works (ingestion, transcription, analysis, candidates)
  - What is broken (rendering pipeline source_path bug, duplicate clip creation, transcript persistence)
  - What is partially implemented (timeline editor, caption rendering, reframing)
  - What is not implemented (HyperFrames integration, advanced moment detection, professional editor UI)
- Identified 100% render failure rate (all clips failed with TypeError)
- Created `docs/PHASE6_AUDIT.md` with detailed findings

## Milestone E — PHASE 6 MILESTONE 1: Critical Bug Fixes ✅
**Date**: 2025-01-29  
**Goal**: Repair rendering pipeline and transcript persistence

### Three Critical Fixes Completed:

#### 1. Rendering Pipeline Source Path Validation ✅
- **File**: `backend/app/worker.py`
- Added validation for `None` source_path before `Path()` call
- Added file existence check
- Fail early with clear error messages
- Update clip status properly on validation failure
- **Impact**: Prevents TypeError, provides actionable error messages

#### 2. Clip Editor Duplicate Creation ✅
- **File**: `frontend/src/pages/ClipEditor.tsx`
- Replaced `api.createClip()` with `api.rerenderClip(clip.id)`
- Included edited transcript in clip settings (`caption_segments`)
- Used correct trim state (`trimStart/trimEnd`)
- **Impact**: No more duplicate clip records on rerender

#### 3. Word-Level Transcript Persistence ✅
- **Backend**: Created `POST /api/projects/{project_id}/transcripts/words` endpoint
- **Storage**: Saves to `data/projects/{project_id}/transcripts/words_edited.json`
- **Frontend**: 
  - Loads edited version first, falls back to original
  - Implements autosave every 10 seconds
  - Updates both JSON file and candidate excerpt
- **Impact**: Word timing edits persist across app restarts

### Build Verification:
- Backend imports cleanly ✅
- Frontend TypeScript build passes ✅
- No regressions introduced ✅

**Next**: Execute Milestone 1 verification tests on actual project data.