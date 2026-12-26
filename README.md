# Clipper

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
