# Foundation progress

## Cross-video depth placement

Depth placement searches the open regions across all sampled masks for a cue, including gaps between speakers. It uses the output aspect ratio for font sizing and aspect-preserving model input. Mask or decode failures fall back per cue while cancellation propagates. Accent ranking uses the current transcript, timing, repetition, emphasis and punctuation. Manual word targeting remains available.

Rendered and inspected three four-second excerpts using the new placement search before the final cue-ranking adjustment. Huberman (16:9) placed CORTISOL between speakers, Goggins (1:1) placed MOTIVATED to the left, and Phelps (9:16 inset) placed WINNING clear of the speaker. All 29 focused checks passed, including synthetic cuts, missing masks, nonfinite predictions, several typefaces and manual overrides. These examples test placement, not a guarantee for unseen footage, arbitrary font coverage or graphics already present in a source.

## Adaptive behind-speaker typography

Reviewed the supplied comfort-zone reference, especially the top headline at 5.97 seconds, the tall lettering at 7.46 seconds and the side placement at 14.93 seconds. The renderer measures letter shapes and tests a fixed placement for the entire accent against the moving subject. It favors a broad top line, tries side positions and uses a foreground line for sparse cues when no readable placement survives. Other layouts keep their existing captions. The browser illustrates the style, with final masking on export.

Verified 19 focused tests, the production frontend build and a 26.5-second 720p Phelps export. Inspected both accents, tightened the side occlusion limit after the first G lost its left stroke, and verified the revised frames. Closely cropped subjects may have only side or foreground titles. The foreground version in the independent timeline draft still does not reproduce the automatic mask.

## Phase 3.7 · Editorial ranking and review

The local multilingual encoder now compares neighboring groups of sentences relative to the whole transcript. Strong changes inside a passage lower its score. A question and its first reply are exempt from that penalty. The ranker checks ordered challenge, turn and result cues in English, Hindi and Hinglish. Creation and recuts accept six moment preferences. Ranked Moments offers source-grounded headline choices without rewriting speech. The camera discounts isolated motion spikes and checks mouth activity on brief speaker turns.

Compared complete Phelps and Huberman transcripts (22,913 and 31,357 words) during development. Weak context-dependent suggestions found during comparison informed the final filters. For the Phelps 5489.87–5516.37 interval, YuNet detected a face centered in the middle half of the vertical crop at all 53 sampled frames (2 fps). This does not verify speaker identity. The frontend build, 23 focused tests and isolated 720p NVENC smoke export passed. The live server restart was blocked by automatic approval. Restart before using the new options. Hindi and Hinglish tests use text fixtures. Human review of multilingual recordings and tight endings remains advisable.

## Phase 3.7 · First editorial pass

Podcast and automatic cuts can keep a complete short answer before the next prompt. Custom targets still apply. The ranking pass penalizes false starts, repeated filler and semantic drift. Ranked Moments pairs the hook with the last transcript sentence. A warning flags tight speaker changes that lack a verified quiet exit. Camera fallback requires a change in mouth activity for a question-driven cut.

Compared the first 6,500 transcript words each from Phelps and Huberman with local audio. The Phelps competitor question moved from outside the top four to first at 57.350–69.106 seconds. The next speaker starts at 69.120 by transcript timing. Check the audio by ear. The comparison prompted additional intro and incomplete-sentence filters. Verified 19 tests, production build and isolated smoke export. No full-length visual or listening review, reference learning or broad multilingual validation yet.

## Phase 3.6 · Reversible workspace redesign

The glass workspace adds recent clip previews, a responsive shell, grouped project settings, theme-aware controls and a Classic UI switch. The pre-design tag is `before-ui-3.6`. There are no changes to processing, rendering or database code.

Verified a production build and Chrome checks for both themes, phone-width pages, project search, form preservation when switching designs, opening Studio without a draft write, moment selection and preview, and selecting exports. Live library checks blocked mutations. The installed API process predates layer separation, so it must be restarted to use that feature. A full cross-browser and assistive-technology review remains open.

An isolated Chrome run against the production bundle and current backend uploaded the short speech fixture, generated a 720p clip, opened separate layers, saved changed text, reloaded the draft and exported a copy. The download returned an MP4 file header. This check used a disposable database and media directory.

## Before Phase 4 · Moment selection and editable generated tracks

Automatic ranking now scores opening context and closing insight, demotes a pause before a reversal and penalizes continuing after an earlier payoff. Reviewed candidate text from the first 3,200 words of a real interview. Added filters for dependent openings seen during review. Human review of newly rendered reference comparisons remains open.

Studio offers Separate captions & motion. The original and layered drafts have separate keys. Verified an isolated API upload, render, draft save and reload with the original preserved. The studio check rendered a changed caption, moved gold accent and camera keys with an empty scratch directory. The frontend build and 14 focused tests passed. Browser interactions and live YouTube failure cleanup remain unverified.

Render scratch files are removed on exit. Downloads use a per-job temporary directory through retries. Five abandoned partial downloads and 51 completed-render ASS scripts were removed locally. Existing media and SRT exports were retained.

## Generated timeline and dark podcast shots

Generated clips open on a pinned version of their actual export. Clean edits remain available separately. Timeline overlays are editable, while caption and motion revisions create a new base. Verified identical file hashes for an existing clip and the timeline base. Added local tile-change detection and continuity between close-ups and shared angles on black sets. The Cinema inset look uses rounded framing and layered captions. Reviewed sampled source and output frames, including the 14.26 second switch to a two-person angle. Speaker identification remains approximate, especially with a single off-camera voice or listener-only shots.

## Export organization

Added persistent project folders, versioned MP4 and SRT filenames, project ZIP names and readable filenames in Analysis and Export Center. Verified the frontend build, collision test, isolated smoke export and an existing playback URL with a descriptive Content-Disposition header. The existing local library produced 41 named MP4s across four folders with zero duplicate filenames.

## Phase 3.5C · Timeline compositing and audio

Added independent project media lanes, a live level mixer, draggable zoom keys with five easing choices, a reusable camera preset, 1440p output and faster encoder settings. Fill framing crops before scaling. Large filter graphs use a script file.

The production frontend build and isolated smoke export passed. The disposable backend/check_studio.py test rendered a 3-second 1440×2560 NVENC timeline with video, PNG, WAV, a title and two eased zoom keys. Verified the overlay color and nonzero solo audio on decode. Checked the existing podcast editor API and backend health. Long projects, browser playback of different codecs and relative export speed remain unmeasured. Browser monitoring approximates the export mix without its output limiter.

## Phase 3.5B · Looks, cinematic camera moves and preview

- Added six looks, transcript-based matching, manual overrides, multi-selection and per-moment export variants. The preview shares the export catalogue and timed phrase planner. Gold line pushes in and holds on the last accent. Journal uses an opening pullback. Camera movement requires an eligible accent.
- Verified multi-selection in the New Project browser UI. Rendered and inspected Gold line and Portrait on the same podcast exchange. H.264 video and AAC audio each measured 26.500 seconds for both 1080×1920 files. Verified preview API, production build, 12 focused tests and an isolated end-to-end smoke export.
- Browser preview approximates font metrics and animation. It uses sample captions before transcription and does not run speaker detection or depth masks. Only Gold line and Portrait received full-size visual inspection on the interview. Other looks have automated phrase and animation checks. Existing renders remain available.

## Phase 3.5A · Speaker detection and highlight selection

- The default speaker cut uses anonymous two-voice clustering and eye-aligned lip motion on shared shots. The short list of interview questions gets an additional voice comparison. Voice vectors are transient. Single shots stay locked to the visible face.
- Ranking considers whether the final thought resolves the opening, demotes filler and repeated conclusions, and skips common promotional phrases. Recuts use transcript corrections. The project count can be overridden for a single best cut or a small batch.
- Automatic cuts reserve headroom and check 10 ms waveform windows for a quiet exit before the next word. The automatic renderer uses a 5 ms de-click fade. Manual timeline boundaries remain user controlled.
- Verified with an unfocused Podcast recut on a full-length interview. The top result kept the host question, cut to the guest at 2.65 s, and retained the guest through the camera change at 10.72 s. Sampled frames around both cuts and measured the final audio. The last 100 ms were quiet. AAC and H.264 both measured 26.500 s at 1080×1920. The frontend build, 10 focused tests and isolated smoke export passed.
- Remaining limits include overlapping speakers, translated or poorly punctuated speech, camera angles hiding the active speaker and sources with no quiet gap. No promise of perfect timing when ASR timestamps drift. Existing exports are preserved. Use a new recut to apply the changes.

## Speaker cut

New projects and recuts default to full-height framing, direct cuts, centered condensed captions and original audio. Other finishes remain selectable. The first wide-to-portrait render caches a hash-checked OpenCV YuNet model under DATA_DIR/models, with Haar fallback offline. Frames stay local. Question punctuation and relative mouth motion guide two-person framing. Overlapping speech, missed faces and incorrect punctuation can still cause wrong selections.

Verified with a 26.28-second 1080×1920 podcast export. Sampled frames showed the host for the question and the guest from 2.56s through the camera edit at 10.64s and the closing line. The Vite build and isolated backend smoke export passed. Check more speakers and moving-camera interviews separately.

See the latest validation below for the current status. Earlier entries record the original checkpoints.

## Phase 3 timeline

- The clip editor opens a clean source proxy, a real waveform and separate caption and title lanes. Draft JSON and uploaded fonts stay in project storage. Exports create new clip records and render the source at output resolution.
- Checked Chrome playback, a Garamond upload, dragging a caption, splitting a scene, restoring the draft and exporting a title plus zoom. The 15.42s timeline produced H.264 at 15.450s and AAC at 15.437s. Inspected two frames for placement. The frontend production build passed.
- The preview uses browser fonts and source audio. Automatic effects remain in the separate editor. Very long timelines, variable frame rate footage and other font families need additional coverage.

## Phase 2C performance and caption layouts

- The worker dispatches two distinct renders and one serial ingest/analysis lane. Face sampling uses sequential decoding for close intervals. Portrait masks use an optional isolated CUDA runtime with CPU fallback. Encoder detection is cached.
- New Project, Analysis and Clip Editor offer centered or lower single lines, sparse background words, or the existing presets. Windows fonts include Baskerville Old Face, Garamond and Gill Sans MT. Fast 60 fps uses scene-aware CPU frame blending. Motion compensation remains slower. NVENC handles encoding on the tested RTX 4050.
- Two overlapping 15.42s original-footage renders at 720x1280 finished in approximately 27s total. The 30 fps depth clip used CUDA and had 463 frames. The 60 fps centered clip had 926 frames. Reviewed sample frames and checked range playback. The frontend build, seven focused tests and the disposable smoke export with TEST_CONTEXT=1 passed. Longer projects and other hardware may perform differently.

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


## Phase 1 validation · 20 December 2026

The browser upload produced three distinct vertical MP4s from a 125-second real interview excerpt. The results screen showed metadata, thumbnail, transcription stage, three completed cards, editor links, subtitles, MP4 and ZIP downloads. FFprobe reported H.264/AAC at 1080 by 1920. Stream durations differed by at most 30 ms. A decoded frame at 0.22 seconds showed the word matching its SRT interval of 0.10 to 0.24 seconds. This spot check does not establish perfect alignment throughout.

Additional evidence
- A 10-minute MKV excerpt yielded 1,909 words and three downloaded exports. Source decoding emitted H.264 reference warnings. All completed outputs passed FFprobe and FFmpeg decoding.
- A dual-voice portrait WebM exercised local speech recognition, caption correction, ASS and SRT output, blur, Windows narration preview and mixing, same-clip rerender and active cancellation. A seeded interrupted render recovered on worker restart. Repeated analysis returned the same job and a concurrent rerender was rejected.
- Invalid MP4 and audio-free MOV failed with actionable messages. Retry was exercised on invalid input. A 480p YouTube download using separate video and audio streams produced a probed 6,779.854-second AV1/Opus file. Available formats and network speed depend on the source.
- Whisper base on CPU and NVIDIA NVENC were exercised. The multilingual small model was cached and tested with Hindi and English. Hindi spelling and mixed-language recognition still require human correction. No GPU Whisper benchmark or forced GPU failure was performed.
- The Vite build passed. Local speech needs no Internet. The optional Edge preview requires network access. No hosted LLM was used.

The editor now reads and writes clip-specific words, supports text corrections, styling, timing, preview, and explicit audio mixing. The worker reports stage milestones and measured transcription position. Download progress is per stream. Browser settings persist the model choice. Old unstarted projects remain in the library. Use a new upload to exercise the new automatic chain.


Final check on the installed system
- backend/acceptance.py exited 0 using the offline small model and a two-voice Hindi/Hinglish WebM. It transcribed 57 words, with 41 in the selected clip. CPU inference took about 69 seconds for 25 seconds of audio under load. The model is more accurate on this fixture than base but slower.
- The final frontend build passed. The backend health endpoint and Vite returned HTTP 200. No source footage, rendered clips, credentials, models or logs are included in the commit.

## Reference presets and processing update

### Phase 2B cinematic finish

- Source-only depth titles use MODNet on short accent windows. Serif, Bold, Outline and Off are available on creation, recuts and in the editor. Slow and quick zooms work independently. The editor supports exact word targeting, mouth-motion framing and stacked two-person portrait layouts.
- The 15.42s interview preview rendered in 25.47s at 720x1280. Reviewed the speaker mask on the chosen word and removed duplicate foreground lettering. Five focused tests and the Vite build passed. Multi-person framing remains heuristic and needs review on other recordings.

- Cinematic now uses only the original footage. Removed automatic stock cutaways, depth titles on inserts and stock downloads. Animated captions, count-ups, drawn accents and optional dialogue-aware audio remain.

### Phase 2A

#### Editorial and podcast update

- Editorial uses the two additional local references for an inset frame, staggered serif headlines, short sans-serif lines, italic tails and timed emphasis on verbatim transcript text. No third-party footage or fonts are bundled.
- Podcast favors direct questions with related answers. It falls back to standalone moments. It infers the exchange from words and timing without confirming speaker identity. Test with python -m pytest backend/test_editorial.py.
- Reviewed real interview cuts. First drafts misclassified tag questions and exposed a strip below the mask. Added direct-question checks and a single inverse clip for the inset.

- Local multilingual MiniLM scores sentence windows against the requested topic and editorial examples. Similar passages are suppressed. Ranked Moments shows component estimates and the selection rationale. Model setup and fallback behavior are in SETUP_WINDOWS.md.
- Natural adds mild detail and contrast. Kinetic adds animated lettering and drawn emphasis for the selected sentence in Story and Punchline. Smooth adds optional FFmpeg motion interpolation. These are procedural graphics. No cloud video generator is connected.
- The frontend build passed. A real 113-minute interview recut produced three new MP4s. The first selection at 3278.14s addressed training with low motivation. Reviewed its caption placement. The 720p interpolation test exceeded the original 180s check window. Use TEST_SMOOTH=1 for the slower check and TEST_CONTEXT=1 to require the local encoder.
- Includes the pending YouTube transfer changes. Live download improvement remains unmeasured.

- Added light and dark form colors, saved theme, Punchline and Story presets, and transcript recuts. Ranked sentence windows favor a strong opening, development and a complete ending. Ranking remains heuristic.
- Same 622.55s English recording with base took 105.02s on CPU and 22.82s with fast GPU transcription on the local RTX 4050. The GPU run including two 1080p exports took about 62s. Performance depends on hardware, model and cache state.
- The full interview recut picked 546.49-558.62s for the first Punchline and 369.33-417.63s for the first Story. Original exports retained. Native dropdown appearance still needs visual verification in both themes.
