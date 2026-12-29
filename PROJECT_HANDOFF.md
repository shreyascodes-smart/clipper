# Clippers — Friendly Project Handoff

This document is the “sit beside the next developer” guide for this project. It explains what the app is, why the important choices were made, where the code lives, how to run it, what is finished, and what should happen next.

## 1. What this project is

### Adaptive typography

Placement is computed per accent. The normalized mask plane is 256 by 448 regardless of output dimensions. The source frame is decoded at its output aspect before segmentation. Portrait inference uses the visible band, then maps its result to the mask plane. Keep ASS coordinates separate from pixel dimensions. The mask search ranks horizontal gaps across multiple sizes and heights, then checks letter coverage per frame. Keep cancellation distinct from recoverable mask failures. Tests in backend/test_depth.py cover cross-format placement and fallback behavior. The word selector favors passage-specific emphasis, timing and punctuation. Avoid adding topic-specific boost lists.

For the automatic renderer, choose Cinema inset and Behind speaker · adaptive. The depth service estimates visible letter coverage over a whole cue at 15 samples per second. Each candidate placement is rejected if too much of a letter-sized strip or the whole word disappears. The position stays fixed during a cue. A readable foreground accent is the fallback for sparse mode. Full-caption layouts already provide the spoken words. Preserve the original footage and verify both wide and tight shots after changing fonts, inset geometry or portrait masks.

### Phase 3.7 · Editorial preferences and review

Choose Moment preference in New Project or Analysis. Balanced is the default. Interview favors exchanges. Four other options approximate the user's reference pacing and structure. The challenge, contrast, journey and lesson samples measured 12.6, 24.6, 48.0 and 33.2 seconds respectively. These are fixed presets derived from local samples. Changing files in the reference folder does not retrain the app. Manual durations disable the length component. The style still defines eligible windows.

`services/moments.py` centers sentence embeddings on the entire transcript. Prefix sums compare five sentences on either side of each possible topic boundary. Rules remain available without the cached encoder. Titles are extractive. Ranked Moments suggests up to three complete spoken lines and persists a chosen title with the candidate PATCH endpoint. Changing a title leaves the hook, timeline, audio and existing filenames intact. `services/story.py` holds preference scoring, story order and multilingual cue lists. Short backchannels need visible mouth movement to trigger a camera switch in a mapped two-person shot. No schema migration or cloud credentials are required.

### Phase 3.7 · Interview boundaries

The first pass builds on the glass branch. In `story.py`, prompt detection and context penalties support the window search in `segmentation.py`. `moments.py` compares the semantic direction of the answer with the final sentence. A short exchange can qualify at eight seconds when it has a full answer before a new prompt or the end of the transcript. Explicit duration settings take priority. Tight changes may appear in automatic results and should be listened to before publication. Ranked Moments shows the opening and closing transcript lines. Use a new recut to evaluate the changes. Existing exports are preserved.

### Phase 3.6 · Interface preview

The design lives on `ui/glass-workspace`. The top bar switches between Glass UI and Classic UI without remounting the project form. The preference uses `clipper.ui` in the current browser and is independent of `clipper.theme`. Classic keeps the switch, accessibility fixes and Studio safeguards. To recover the exact pre-design code with a clean working tree, run `git switch -c restored-ui before-ui-3.6` from the project root. The tag points to `7cd1cad`. Restart the app after switching versions. Git changes code only. The project database and media remain local.

Start with `frontend/src/App.tsx`, `workspace.css`, and `pages/WorkspaceHome.tsx`. The dashboard reuses the existing project, clip, provider and system polling. Its previews seek into up to three existing exports. No generated thumbnail files or external fonts are required. Studio retains a dark monitor in both themes. Layered edits require the backend with the `layers` parameter on the Studio route.

### Before Phase 4

Use a new analysis or recut to apply the hook and closing-thought rules in `backend/app/services/segmentation.py`. They run alongside semantic scoring in `moments.py`. They cannot repair transcription errors or guarantee a satisfying answer.

In Studio, **Separate captions & motion** opens `?layers=true`. The first request uses `layered.py` to render a clean speaker-framed copy, then uses editorial drawing cues, titles and zoom keys to build a new draft. The exact generated cut stays available. The layered draft starts from generation settings, so open it before adding your own overlays. Masks become foreground titles, decorative lines use text glyphs, and some animated lettering, karaoke and camera easing are approximations. Each opened version caches one clean MP4 under previews for reliable edits and export. Keep pinned media, drafts, transcripts and mono audio used for recuts. Export paths can be hard links sharing storage. Render scratch and download fragments are disposable after the job finishes.

Run `backend/smoke.py` and `backend/check_studio.py` from the backend directory using the repository virtual environment to verify separate drafts and rendered layers.

Clippers is a local-first Windows application for turning long podcast/interview videos into polished vertical clips. The creative rule is simple: keep the real speaker as the hero. Use original footage, restrained cinematic reframing, readable premium typography, and captions that support the answer instead of turning every frame into a template.

The repository is at `D:\clippers tool`. The frontend is React/Vite and the backend is FastAPI/Python. Media, project state, generated clips, and exports live under the repository’s `data` directory so the app can work without sending private recordings to a hosted service.

## 2. Run it on Windows

From PowerShell:

```powershell
cd 'D:\clippers tool'
python launch.py
```

Open:

- Frontend: http://127.0.0.1:5173/
- Backend health: http://127.0.0.1:8000/health

Useful checks:

```powershell
cd 'D:\clippers tool\backend'
python -m pytest -q test_looks.py test_dialogue.py test_depth.py test_editorial.py
python check_studio.py
cd '..\frontend'
npm run build
```

Do not run a huge test loop after every visual tweak. Run the smallest relevant check, then one smoke/build check before committing.

## 3. How a project flows

1. A user creates a project from a local video or YouTube URL.
2. The backend ingests the source and stores metadata/transcript data under `data/projects/<project-id>`.
3. Transcription, dialogue analysis, key-moment ranking, speaker analysis, and render preparation produce candidate clips.
4. A generated clip is exported into `data/exports/<project-name>/` using a descriptive, collision-safe filename and matching `.srt` when captions exist.
5. The timeline editor opens the generated export as its visual base. This is intentional: the editor must show exactly what the viewer saw in the generated clip. A separate “source draft” remains available when someone wants to rebuild from the raw source.

## 4. Important architecture

### Backend

- `backend/app/main.py` — FastAPI application and route registration.
- `backend/app/api/` — project, clip, render, and editor endpoints.
- `backend/app/services/editorial.py` — moment scoring, dialogue boundaries, and editorial selection.
- `backend/app/services/speaker.py` — active-speaker/face continuity and speaker-first camera decisions.
- `backend/app/services/looks.py` — named visual looks and style options, including Cinema inset.
- `backend/app/services/depth.py` — cinematic zoom/keyframe depth decisions.
- `backend/app/services/rendering.py` — ffmpeg composition, captions, reframing, quality and export settings.
- `backend/app/services/studio.py` — timeline state, generated-base pinning, previews, and edit renders.
- `backend/app/models/` — persisted project, clip, edit, and render data models.

### Frontend

- `frontend/src/` contains the React app and route screens.
- The Studio timeline has two deliberate modes: generated clip editing (faithful to the exported result) and raw/source editing (a rebuild from source).
- `GeneratedControls` lets the user adjust generated words, camera zoom/depth, and render a new generated base.
- The timeline supports caption/media lanes, preview, keyframe controls, audio controls, look selection, and export settings.

## 5. What has been completed

- Foundation and local project workflow.
- Phase 1 analysis/transcription/ranking/render pipeline.
- Phase 2A/2B/2C performance, motion-graphics foundations, original-footage rule, and faster download/render paths.
- Phase 3 professional timeline editor, live preview, custom typography hooks, draggable caption editing, and project-aware exports.
- Phase 3.5A speaker-first framing, face/lip continuity, stronger key-moment boundaries, and prevention of clips ending mid-word.
- Phase 3.5B multiple premium looks, style previews, selectable variants, restrained typography, cinematic zooms, and Cinema inset treatment.
- Phase 3.5C multi-layer timeline composition, audio mixer state, keyframe easing, 1440p export path, and faster encoder options.
- Export organization: every project receives its own folder; filenames are descriptive and collision-safe rather than repeated generic names.
- Generated timeline fidelity: opening a generated clip now pins the actual generated MP4 and exposes a source-draft link instead of silently showing a different composition.

## 6. Creative decisions to preserve

- Speaker framing comes first. Do not crop the speaker in half or replace the subject with unrelated stock footage.
- Use original footage only for B-roll/motion treatment unless the user explicitly changes that rule.
- Select complete thoughts, including the question/answer setup when it improves the moment. Never cut through a word.
- Typography should feel editorial and premium: use a style only when it improves comprehension or hook strength; do not put giant text behind the speaker on every frame.
- Generated output and the generated timeline must match. Source editing is an explicit alternate mode.
- Visual polish should remain natural: modest push-ins, face-aware reframing, clean captions, and audio clarity beat noisy transitions.

## 7. Known limitations

Local Whisper/CPU transcription can be slow on very long videos; GPU acceleration and batching are the next performance frontier. Face/speaker detection is heuristic and can need manual correction in difficult multi-person shots. Motion graphics are intentionally restrained rather than a full After Effects replacement. Remote YouTube speed still depends on the source/CDN and available downloader configuration.

## 8. Recommended next work (Phase 4)

Priorities should be: a reliable GPU worker/queue with parallel safe jobs; richer active-speaker selection for multi-person conversations; a polished keyframe/timeline UX with undo/redo; font management and licensed premium font presets; render progress/cancellation recovery; and a small visual regression set built from the supplied reference clips. Keep the original-footage rule and generated-base fidelity while doing this.

## 9. Guidance for the next AI or developer

Start by reading `README.md`, `PROGRESS.md`, `ROADMAP.md`, `ARCHITECTURE.md`, this file, and the current git log. Inspect the supplied reference clips before changing editorial behaviour. Preserve existing user data under `data`; do not delete exports or reset the repository to solve a visual issue. Make focused patches, run focused tests, run one build/smoke check, update the documentation, and commit only the requested work. If a visual result is wrong, reproduce it with the real project/clip and explain the decision before broad refactoring.

The current branch is `main`. GitHub is the source-of-truth for code history; this handoff file is the source-of-truth for project intent and operational context.
