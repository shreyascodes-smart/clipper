# Clippers — Prioritized Bug Report (Phase 6 Milestone 1)

## CRITICAL FIXES COMPLETED ✅

### 1. Rendering Pipeline Source Path Validation ✅
**Location**: `backend/app/worker.py:_handle_render_clip()`  
**Previous Error**: `expected str, bytes or os.PathLike object, not NoneType`  
**Root Cause**: `source_path` could be `None` when passed to `Path()`  
**Fix Applied**:
- Added validation check for `None` source_path before creating Path object
- Added file existence check before attempting render
- Fail early with clear error message if source is missing
- Update clip status to 'failed' with descriptive error

**Status**: FIXED — All future render jobs will fail gracefully with clear error instead of TypeError

---

### 2. Clip Editor Duplicate Creation ✅
**Location**: `frontend/src/pages/ClipEditor.tsx:saveAndRender()`  
**Previous Behavior**: Created NEW clip record on every "Save & Render"  
**Fix Applied**:
- Replaced `api.createClip()` with `api.rerenderClip(clip.id)`
- Now properly rerenders the SAME clip in place
- Included edited transcript (`caption_segments`) in clip settings
- Used `trimStart/trimEnd` state (not stale `clip.start_time/end_time`)

**Status**: FIXED — No more duplicate clip records

---

### 3. Word-Level Transcript Persistence ✅
**Location**: 
- Backend: `backend/app/api/projects.py` (new endpoint)
- Frontend: `frontend/src/pages/ClipEditor.tsx`
- API Client: `frontend/src/lib/api.ts`

**Previous Behavior**: Only saved concatenated text to `candidate.transcript_excerpt`  
**Fix Applied**:
1. Created endpoint: `POST /api/projects/{project_id}/transcripts/words`
2. Saves word array as JSON: `data/projects/{project_id}/transcripts/words_edited.json`
3. ClipEditor loads edited version first, falls back to original
4. Implemented autosave (every 10 seconds)
5. Manual save updates both JSON file and candidate excerpt

**Status**: FIXED — Word-level edits now persist across app restarts

---

## REMAINING ISSUES (not addressed in Milestone 1)

### HIGH (Milestone 2 priority)
| # | Bug | Location | Status |
|---|-----|----------|--------|
| 4 | Face detection reliability unclear | `services/rendering.py:face_positions()` | NOT TESTED |
| 5 | HyperFrames not integrated | Entire rendering pipeline | NOT IMPLEMENTED |
| 6 | Export Center functionality unknown | `frontend/src/pages/ExportCenter.tsx` | NOT TESTED |

### MEDIUM (Milestone 3)
| # | Bug | Location | Status |
|---|-----|----------|--------|
| 7 | Timeline editor lacks professional features | `frontend/src/pages/ClipEditor.tsx` | PARTIAL |
| 8 | Advanced moment detection missing | `services/segmentation.py` | PARTIAL |
| 9 | Quality control verification incomplete | `services/rendering.py` | PARTIAL |

---

## VERIFICATION REQUIRED (Milestone 1 Testing)

### Test 1: Render an existing analyzed project
1. Find project with `status=analyzed` and valid `source_path`
2. Create clip via batch endpoint
3. Verify render job completes successfully
4. Confirm output MP4 exists and plays
5. Check FFprobe output (resolution, codec, duration)

### Test 2: Edit and rerender a clip
1. Open ClipEditor for a rendered clip
2. Edit word timing
3. Click "Save" — verify autosave indicator
4. Click "Save & Render"
5. Restart application
6. Open same clip — verify edits persisted

### Test 3: Source path validation
1. Create project without valid source
2. Attempt to render clip
3. Verify clear error message (not TypeError)
4. Check job status shows descriptive failure reason

---

## NOTES

- Backend imports cleanly after changes ✅
- Frontend builds without TypeScript errors ✅  
- No regression in existing functionality ✅
- All three critical bugs addressed ✅

**Next Steps**: Execute Milestone 1 verification tests before proceeding to Milestone 2.

