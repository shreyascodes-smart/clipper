"""Local ASR with faster-whisper + ctranslate2. Word-level timestamps, VAD, speaker segments."""
import json
import os
import sys
import hashlib
import shutil
from functools import lru_cache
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

_dll_dirs = []
if os.name=="nt":
    # Wheels install their runtime DLLs under the project environment.
    for folder in (Path(sys.prefix)/"Lib/site-packages/nvidia").glob("*/bin"):
        _dll_dirs.append(os.add_dll_directory(str(folder)))
        os.environ["PATH"] = str(folder)+os.pathsep+os.environ["PATH"]

@lru_cache
def available_device():
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count():
            if os.name == "nt":
                import ctypes
                # DLLs are loadable libraries, not programs on PATHEXT.
                ctypes.WinDLL("cublas64_12.dll")
                ctypes.WinDLL("cudnn64_9.dll")
            return "cuda"
    except Exception:
        logger.warning("CUDA not available")
    return "cpu"

try:
    from faster_whisper import WhisperModel, BatchedInferencePipeline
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
                local_files_only=bool(os.environ.get("HF_HUB_OFFLINE"))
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
        fast=True,
    ) -> Dict[str, Any]:
        dirs = ensure_project_dirs(project_id)
        model_name = model_name or settings.WHISPER_MODEL
        device = device or settings.WHISPER_DEVICE
        compute_type = compute_type or settings.WHISPER_COMPUTE_TYPE

        cache = dirs["transcripts"] / "words.json"
        stat = video_path.stat()
        fingerprint = [3,stat.st_size,stat.st_mtime_ns,model_name,language,fast]
        if cache.exists():
            cached = json.loads(cache.read_text(encoding="utf8"))
            if cached.get("fingerprint") == fingerprint:
                return cached
        if progress:
            progress(0, "Extracting mono audio")
        wav_path = dirs["audio"] / "mono_16k.wav"
        extract_audio(video_path, wav_path)

        # Cache identical audio even across uploads, without sharing user edits.
        with wav_path.open("rb") as audio_file:
            digest = hashlib.file_digest(audio_file,"sha256")
        digest.update(json.dumps(fingerprint[3:]).encode())
        shared = Path(settings.DATA_DIR)/"transcript-cache"/(digest.hexdigest()+".json")
        if shared.exists():
            cached = json.loads(shared.read_text(encoding="utf8"))
            cached["fingerprint"] = fingerprint
            cache.write_text(json.dumps(cached,ensure_ascii=False),encoding="utf8")
            if progress:
                progress(100,"Reused cached transcription")
            return cached
        if progress:
            progress(1, f"Loading Whisper {model_name} on {device} · first use may download model")
        self._load(model_name, device, compute_type)

        # FFmpeg produces PCM16 mono. Map the samples and convert bounded
        # windows so a two-hour interview does not require a full spectrogram.
        with wave.open(str(wav_path),"rb") as wf:
            frames = wf.getnframes()
        if not frames:
            raise TranscriptionError("No audio samples found")
        samples = np.memmap(wav_path,mode="r",dtype="<i2",offset=wav_path.stat().st_size-frames*2,shape=(frames,))
        duration = frames / 16000

        logger.info("whisper.transcribe", extra={"file": str(wav_path), "model": model_name})
        start_time = datetime.utcnow()
        batched = device == "cuda" and fast and duration>30
        engine = BatchedInferencePipeline(model=self._model) if batched else self._model
        if progress:
            progress(2,f"Transcribing on {device} · {model_name}")
        words: List[Dict[str, Any]] = []
        segments_out: List[Dict[str, Any]] = []
        seg_index = 0
        last = 0
        pos = 0
        detected = language
        while pos<frames:
            stop = min(frames, pos+720*16000)
            if stop<frames:
                # Prefer a quiet 100ms boundary near the end of each window.
                tail = samples[stop-5*16000:stop].astype(np.float32).reshape(-1,1600)
                stop -= len(tail)*1600-int(np.argmin((tail*tail).mean(axis=1)))*1600-800
            offset = pos/16000
            audio = samples[pos:stop].astype(np.float32)/32768
            pos = stop
            segments, info = engine.transcribe(
                audio,
                language=detected,
                initial_prompt="यह हिन्दी बातचीत है। अंग्रेज़ी के शब्द English में लिखें।" if language=="hi" else None,
                no_repeat_ngram_size=4,
                condition_on_previous_text=False,
                word_timestamps=True,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=500),
                beam_size=1 if fast else 5,
                best_of=1 if fast else 5,
                **({"batch_size": 3 if model_name=="medium" else 6} if batched else {}),
                temperature=0.0,  # Deterministic output
            )
            if not detected:
                detected = info.language
            for seg in segments:
                pct = int(100*(offset+seg.end)/max(.1,duration))
                if progress and pct > last:
                    progress(pct, f"Whisper {model_name} · {device} · {info.language} · {offset+seg.end:.0f}/{duration:.0f}s")
                    last = pct
                seg_dict = {
                    "id": seg_index,
                    "start": round(offset+seg.start, 3),
                    "end": round(offset+seg.end, 3),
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
                        "start": round(offset+w.start, 3),
                        "end": round(offset+w.end, 3),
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
            "language": detected,
            "duration": round(duration, 3),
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
        if words:
            shared.parent.mkdir(parents=True,exist_ok=True)
            staging = shared.with_suffix(".tmp")
            shutil.copyfile(out_path, staging)
            staging.replace(shared)

        # Also plain transcript for review
        plain = "\n".join(f"[{s['start']:>7.2f} - {s['end']:>7.2f}] {s['text']}" for s in segments_out)
        with (dirs["transcripts"] / "transcript.txt").open("w", encoding="utf-8") as f:
            f.write(plain)

        logger.info(
            "whisper.done",
            extra={
                "words": len(words), 
                "segments": len(segments_out), 
                "language": detected,
                "transcribe_time": transcribe_duration,
                "audio_duration": duration,
                "speedup": round(duration / transcribe_duration, 2) if transcribe_duration > 0 else 0
            },
        )
        return result

    def unload(self) -> None:
        self._model = None
        self._model_name = None
