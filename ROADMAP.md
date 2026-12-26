# Clipper roadmap

## Phase 1 · Local clipping foundation
See PROGRESS.md for the validation matrix and SETUP_WINDOWS.md for use. Keep the regression fixtures disposable and leave private footage out of Git. Preserve the single-worker configuration on this laptop.

## Maintenance
- Measure accuracy on additional natural Hindi and mixed-language conversations. Verify GPU transcription with compatible CUDA libraries before changing the local CPU setting.
- Test more interviews with overlapping voices and moving cameras. Phase 3.5A matches two voice clusters to visible lip motion on shared shots, with visual fallback. Keep center and blur options available.
- Keep hosted inference disabled unless the selected account has verified free-tier access with billing disabled.
- Repeat crash recovery tests on actual power interruptions when practical. Current tests use persisted interrupted state.

## Editing
Phase 3.5B adds a visual look picker and live preview, speech-timed graphics, custom camera settings and export variants. Phase 3.5C adds independent media tracks, audio mixing, eased zoom keys and 1440p exports.

Phase 2 added local ranking, caption presets and GPU processing. Phase 3 adds a source-based timeline with linked scene audio, timed captions, titles, font imports and versioned exports. See SETUP_WINDOWS.md for controls.

## Deferred work
Phase 4 covers conversational editing and Phase 5 covers content intelligence. Future mixer extensions could include equalization and automation envelopes.
