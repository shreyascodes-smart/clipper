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