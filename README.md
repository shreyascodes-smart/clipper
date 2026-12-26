# Clipper

## Finding your videos

Open `data/exports` in the project directory. Each new project gets one Windows-safe folder. Duplicate titles and repeat exports receive numbered suffixes. MP4 and SRT names include the project, highlight, source timestamp, style and resolution. Download all creates a project-named ZIP of current completed clips. Earlier render versions remain in the local folder.

Keep the internal `data/projects` workspace intact. Export files use hard links when possible, so use a copy for external in-place editing. Browser downloads follow the browser's download location.

## Editing a timeline

Open **Edit clip** to work on the generated MP4 with its original framing, graphics, captions and audio. The timeline pins that version and saves cuts and new layers separately. **Generated captions & motion** can revise timed words and effects by rendering a new base copy. Do this before adding layers because timeline edits stay with their original base. **Open source draft** opens a separate clean edit with independent captions and any existing source draft.

Choose **Cinema inset** in Typography & motion for a rounded portrait window with layered type and occasional words behind the speaker. Behind-speaker accents on other portrait looks also use the inset. Turn them off and select Podcast for the full-height cut.

Add media at the playhead using MP4, WebM, PNG, JPEG, WAV, MP3 or M4A. Each import gets its own lane, up to 16 imports and 512 MB each. Drag a block to move it, its edges to trim, or its picture to position it. Bring to front changes picture stacking below text. Imported tracks stay at their timeline times when scenes move and trim to the new end if you shorten the timeline. Removing a layer keeps its project file for undo and previous versions.

Select a scene and place the playhead inside it. Use **Camera** to add zoom keys, drag diamonds to retime them and choose easing for the scene. Save motion stores one reusable camera preset in this browser. Apply motion fits it to the new scene length.

Use **Audio mixer** for source, imported and master levels. Solo and mute control audio independently from picture visibility. Fade sets both ends of an imported audio track. Choose 720p, 1080p or 1440p, select quality or fast encoding, then export a copy. Fast mode uses NVENC p2 or x264 veryfast when available. Higher output resolution does not recover detail missing from the source.

## Preview and compare looks

Open **New Project → Typography & motion**. A six-second preview plays on a local file, or on an illustrated sample until footage is available. The default **Auto** chooses from Podcast, Gold line, Portrait, Drive, Pulse and Journal using transcript cues, pace and duration. To lock a look, click its card. **Select multiple** limits Auto to the selected cards. **Export all** makes one file per selected look per moment, so three moments and two looks generate six files. Use **Best moment only** on the Analysis page for a quick comparison.

Expand **Customize** to change font, motion graphic, placement, camera, behind-speaker accents or frame rate. Changing the look resets visual overrides. On transcribed sources the preview uses timed phrases and offers a jump to the final accent when available. It is a muted 9:16 design preview. Tracking, depth masks, interpolation, grading and finish-specific framing run on export. Preview crop affects only the player. Missing Windows fonts can cause substitutions.

## Speaker cuts and highlights

On an existing project, open Analysis, choose **Podcast** and **Speaker cut**, then choose **Best moment only** or a batch size. Generate new cuts to apply the updated ranking and audio boundaries. Old exports keep their original trims.

Two-person shots use voice changes and mouth movement. For speaker analysis the first use downloads the [ONNX Community quantization of WeSpeaker VoxCeleb ResNet34 LM](https://huggingface.co/onnx-community/wespeaker-voxceleb-resnet34-LM) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)) and the face tracker uses OpenCV YuNet. Model files are checked by SHA-256 and cached under the local data directory. Voice features are computed locally in memory. If the models are unavailable the editor falls back to visual tracking. Crosstalk, inaccurate timestamps, and off-camera speech can still produce imperfect cuts.

Clipper turns spoken videos into ranked, captioned highlights on Windows. Local uploads run with faster-whisper, OpenCV and FFmpeg. The default export is up to three distinct vertical H.264/AAC MP4s at 1080 by 1920. Available speech determines how many clips can be made.

## Start
Follow [Windows setup](SETUP_WINDOWS.md), then run Start-Clipper.cmd. Open New Project, choose a recording and review the results on the analysis page. Use Edit clip for timing, caption appearance, framing and optional narration. Save edits before leaving the editor. Download individual MP4 or SRT files, or collect finished videos in a ZIP.

## Privacy and limits
The core uses no paid API. Models require an initial download. YouTube ingestion and Edge voice generation use the network. Windows speech is available offline. Only import material you are authorized to process. Keep the app on loopback because project assets are accessible locally.

Scores are editing heuristics. Check caption accuracy, cropping and context before publishing. The ranker requires a spoken soundtrack. One job runs at a time to control memory.

## Engineering
- [Architecture](ARCHITECTURE.md)
- [Audit](PROJECT_AUDIT.md)
- [Phase 1 validation and known limitations](PROGRESS.md)
- [Roadmap](ROADMAP.md)

## License

MIT
# Project handoff

For a friendly, detailed guide to the architecture, completed phases, creative rules, run commands, known limits, and next priorities, read [PROJECT_HANDOFF.md](PROJECT_HANDOFF.md).

