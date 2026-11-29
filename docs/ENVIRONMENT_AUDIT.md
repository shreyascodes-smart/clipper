# Environment Audit — Clippers Tool
Audited: 2026-11-27 | Platform: Windows 10 Home Single Language (2009, build 26100.1.amd64fre) | Architecture: x64

## Hardware
| Component | Detail |
|---|---|
| CPU | 13th Gen Intel(R) Core(TM) i7-13700HX |
| RAM | 16 GB (17,179,869,184 bytes), 4800 MT/s, SK Hynix |
| GPU 1 | Intel(R) UHD Graphics, ~1 GB shared |
| GPU 2 | NVIDIA GeForce RTX 4050 Laptop GPU, 4 GB VRAM (6,141 MiB) |
| NVIDIA Driver | 32.0.16.1742 |
| CUDA | UMD Version 13.4 (nvidia-smi 617.42) |
| Storage | To be verified at runtime (data dir: D:\clippers tool\data) |

## Runtimes & Tools
| Tool | Version | Status |
|---|---|---|
| Python | 3.14.6 | Installed |
| pip | 26.2.1 | Installed |
| Node.js | v24.18.1 | Installed |
| npm | 11.5.2 | Installed |
| Git | 2.55.0.windows.4 | Installed |
| FFmpeg | 8.1.2 (gyan.dev build) | Installed, NVENC + CUDA + CUVID enabled |
| FFprobe | 8.1.2 | Installed |
| torch | Not installed | — |
| dotnet | Not checked | — |

## Python ML / Backend Packages (installed via pip)
fastapi 0.133.1, uvicorn 0.41.0, pydantic 2.13.4, SQLAlchemy 2.0.36, aiosqlite 0.20.0,
faster-whisper 1.2.1, ctranslate2 4.9.0, opencv-python 5.0.0.93, opencv-contrib-python 5.0.0.93,
mediapipe 1.1.1, numpy 2.4.3, psutil 7.2.2, python-multipart 0.0.12, python-dotenv 1.0.1,
av (PyAV) 19.0.2, httpx, requests, pytest 8.3.4, pytest-asyncio 0.24.0, ruff 0.8.0

Not installed: torch (CPU-only ASR via ctranslate2 is the default path).

## FFmpeg Build Capabilities
--enable-nvenc --enable-cuda-llvm --enable-cuvid --enable-nvdec --enable-amf --enable-libmp3lame --enable-libopus --enable-libvorbis --enable-libx264 --enable-libx265 --enable-libass --enable-libfreetype --enable-libfribidi --enable-libvmaf --enable-whisper

## Nodes Packages (registry-checked)
- rea-agents: 6.10.1
- hyperframes: 0.9.102

## Assessment
- Local ASR: faster-whisper + ctranslate2 on CPU is viable; CUDA path requires nvidia-ctk / ctranslate2 CUDA build (verify at runtime).
- Face/visual analysis: OpenCV + MediaPipe available locally — no heavy model downloads required for basic face detection.
- Hardware encoding: NVENC (H.264/HEVC) available on RTX 4050; Intel QSV/AMF as fallbacks.
- 16 GB RAM is sufficient for single-clip rendering + ASR; concurrent renders should be limited (default concurrency: 1–2).
- No Docker/Redis/k8s present — SQLite job queue + in-process worker matches the constraint "no unnecessary services".

## Constraints
- Windows PowerShell lacks `head`/`tail` Unix utilities; use `Select-Object` / `Get-Content` equivalents in scripts.
- PyTorch absent: prefer ctranslate2/faster-whisper and ONNX/OpenCV over torch-dependent stacks.