"""Local ASR with faster-whisper + ctranslate2. Word-level timestamps, VAD, speaker segments."""
import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import wave

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.services.storage import ensure_project_dirs

setup_logging()
import logging
logger = logging.getLogger("clippers.transcription")

settings = get_settings()

try:
    from faster_whisper import WhisperModel
    WHISPER_AVAILABLE = True
except Exception as exc:  # pragma: no cover - depends on install
    WHISPER_AVAILABLE = False
    logger.warning("faster-whisper unavailable: %s", exc)


class TranscriptionError(Exception):
    pass


def extract_audio(video_path: Path, wav_path: Path) -> None:
    """Extract 16 kHz mono WAV for ASR."""
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        settings.FFMPEG_BIN, "-y", "-v", "error",
        "-i", str(video_path),
        "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
        str(wav_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise TranscriptionError(f"audio extraction failed: {res.stderr.strip()[-1000:]}")


def read_wav_as_array(wav_path: Path) -> np.ndarray:
    """Read a WAV file and return a float32 numpy array normalized to [-1, 1]."""
    with wave.open(str(wav_path), "rb") as wf:
        n_channels = wf.getnchannels()
        sample_width = wf.getsampwidth()
        framerate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if sample_width == 2:
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sample_width == 1:
        audio = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128) / 128.0
    elif sample_width == 4:
        audio = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise TranscriptionError(f"Unsupported sample width: {sample_width}")

    if n_channels > 1:
        audio = audio.reshape(-1, n_channels).mean(axis=1)

    return audio


class Transcriber:
    def __init__(self) -> None:
        self._model = None
        self._model_name: Optional[str] = None

    def _load(self, model_name: str, device: str, compute_type: str) -> None:
        if not WHISPER_AVAILABLE:
            raise TranscriptionError("faster-whisper is not installed")
        if self._model is not None and self._model_name == model_name:
            return
        logger.info("whisper.load", extra={"model": model_name, "device": device, "compute_type": compute_type})
        
        # Optimize for RTX 4050: num_workers for parallel processing
        num_workers = 1
        try:
            self._model = WhisperModel(
                model_name, 
                device=device, 
                compute_type=compute_type,
                num_workers=num_workers,
                cpu_threads=6,
                download_root=None,
                local_files_only=False
            )
            self._model_name = model_name
            logger.info("whisper.loaded", extra={"model": model_name, "num_workers": num_workers})
        except Exception as exc:
            logger.error("whisper.load_failed", extra={"error": str(exc)})
            raise TranscriptionError(f"Failed to load Whisper model: {exc}")

    def transcribe(
        self,
        video_path: Path,
        project_id: str,
        model_name: str | None = None,
        device: str | None = None,
        compute_type: str | None = None,
        progress=None,
        language=None,
    ) -> Dict[str, Any]:
        dirs = ensure_project_dirs(project_id)
        model_name = model_name or settings.WHISPER_MODEL
        device = device or settings.WHISPER_DEVICE
        compute_type = compute_type or settings.WHISPER_COMPUTE_TYPE

        cache = dirs["transcripts"] / "words.json"
        stat = video_path.stat()
        fingerprint = [2,stat.st_size,stat.st_mtime_ns,model_name,language]
        if cache.exists():
            cached = json.loads(cache.read_text(encoding="utf8"))
            if cached.get("fingerprint") == fingerprint:
                return cached
        if progress:
            progress(0, "Extracting mono audio")
        wav_path = dirs["audio"] / "mono_16k.wav"
        extract_audio(video_path, wav_path)

        if progress:
            progress(1, f"Loading Whisper {model_name} on {device}")
        self._load(model_name, device, compute_type)

        # Read WAV as numpy array to bypass av.open (PyAV metadata_errors incompatibility)
        audio = read_wav_as_array(wav_path)

        logger.info("whisper.transcribe", extra={"file": str(wav_path), "model": model_name})
        start_time = datetime.utcnow()
        segments, info = self._model.transcribe(
            audio,
            language=language,
            initial_prompt="यह हिन्दी बातचीत है। अंग्रेज़ी के शब्द English में लिखें।" if language=="hi" else None,
            no_repeat_ngram_size=4,
            condition_on_previous_text=False,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=500),
            beam_size=5,  # Balance between speed and accuracy
            best_of=5,
            temperature=0.0,  # Deterministic output
        )


        words: List[Dict[str, Any]] = []
        segments_out: List[Dict[str, Any]] = []
        seg_index = 0
        last = 0
        for seg in segments:
            pct = int(100*seg.end/max(.1,info.duration))
            if progress and pct > last:
                progress(pct, f"Whisper {model_name} · {device} · {info.language} · {seg.end:.0f}/{info.duration:.0f}s")
                last = pct
            seg_dict = {
                "id": seg_index,
                "start": round(seg.start, 3),
                "end": round(seg.end, 3),
                "text": seg.text.strip(),
                "speaker": None,
                "avg_logprob": round(seg.avg_logprob, 3),
                "no_speech_prob": round(seg.no_speech_prob, 3),
                "words": [],
            }
            for w in seg.words or []:
                word_dict = {
                    "energy": round(float(np.std(audio[int(w.start*16000):max(int(w.start*16000)+1,int(w.end*16000))])) if w.start*16000<len(audio) else 0,4),
                    "word": w.word,
                    "start": round(w.start, 3),
                    "end": round(w.end, 3),
                    "probability": round(w.probability, 3),
                    "speaker": None,
                }
                seg_dict["words"].append(word_dict)
                words.append(word_dict)
            segments_out.append(seg_dict)
            seg_index += 1

        transcribe_duration = (datetime.utcnow() - start_time).total_seconds()
        result = {
            "fingerprint": fingerprint,
            "language": info.language,
            "duration": round(info.duration, 3),
            "word_count": len(words),
            "segment_count": len(segments_out),
            "segments": segments_out,
            "words": words,
            "transcribed_at": datetime.utcnow().isoformat(),
            "model": model_name,
            "device": device,
        }

        out_path = dirs["transcripts"] / "words.json"
        tmp = out_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(result, ensure_ascii=False), encoding="utf8")
        tmp.replace(out_path)

        # Also plain transcript for review
        plain = "\n".join(f"[{s['start']:>7.2f} - {s['end']:>7.2f}] {s['text']}" for s in segments_out)
        with (dirs["transcripts"] / "transcript.txt").open("w", encoding="utf-8") as f:
            f.write(plain)

        logger.info(
            "whisper.done",
            extra={
                "words": len(words), 
                "segments": len(segments_out), 
                "language": info.language,
                "transcribe_time": transcribe_duration,
                "audio_duration": info.duration,
                "speedup": round(info.duration / transcribe_duration, 2) if transcribe_duration > 0 else 0
            },
        )
        return result

    def unload(self) -> None:
        self._model = None
        self._model_name = None
