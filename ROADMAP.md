# Clipper roadmap

## Phase 1 · Local clipping foundation
See PROGRESS.md for the validation matrix and SETUP_WINDOWS.md for use. Keep the regression fixtures disposable and leave private footage out of Git. Preserve the single-worker configuration on this laptop.

## Maintenance
- Measure accuracy on additional natural Hindi and mixed-language conversations. Verify GPU transcription with compatible CUDA libraries before changing the local CPU setting.
- Test additional long interviews and shot changes. Face tracking follows a prominent face and cannot identify who is speaking. Keep center and blur options available.
- Keep hosted inference disabled unless the selected account has verified free-tier access with billing disabled.
- Repeat crash recovery tests on actual power interruptions when practical. Current tests use persisted interrupted state.

## Deferred work
Phase 2 covers advanced editing, Phase 3 the timeline, Phase 4 conversational editing and Phase 5 content intelligence. None are part of the current implementation.
