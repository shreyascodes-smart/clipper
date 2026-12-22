"""Application configuration. All cloud-AI spend defaults to ₹0 (opt-in only)."""
from functools import lru_cache
from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    # --- App ---
    APP_NAME: str = "Clippers Tool"
    DEBUG: bool = False
    DATA_DIR: str = "D:/clippers tool/data"
    SECRET_KEY: str = "dev-secret-change-me"

    # --- FFmpeg ---
    FFMPEG_BIN: str = "ffmpeg"
    FFPROBE_BIN: str = "ffprobe"

    # --- Concurrency / resources (optimized for RTX 4050 6GB VRAM) ---
    MAX_CONCURRENT_RENDERS: int = 2  # 2 concurrent NVENC renders for RTX 4050
    MAX_ANALYSIS_JOBS: int = 1  # Keep 1 to avoid VRAM contention with Whisper
    RAM_SAFETY_PERCENT: int = 80
    GPU_VRAM_SAFETY_PERCENT: int = 85

    # --- ASR (GPU accelerated) ---
    WHISPER_MODEL: str = "base"  # base model for RTX 4050 (faster, good accuracy)
    WHISPER_DEVICE: str = "cuda"   # GPU acceleration (5-10x faster than CPU)
    WHISPER_COMPUTE_TYPE: str = "float16"  # float16 for GPU speed optimization

    # --- Output presets (optimized for speed + quality) ---
    OUTPUT_WIDTH_1080P: int = 1080
    OUTPUT_HEIGHT_1080P: int = 1920
    OUTPUT_WIDTH_720P: int = 720
    OUTPUT_HEIGHT_720P: int = 1280
    DEFAULT_FPS: int = 30
    DEFAULT_PRESET: str = "fast"   # NVENC hardware encoder (fast is faster than medium)
    DEFAULT_CRF: int = 23  # Good quality for NVENC
    DEFAULT_AUDIO_BITRATE: str = "128k"

    # --- YouTube ingestion (yt-dlp optimized) ---
    YTDLP_ENABLED: bool = True
    YTDLP_FORMAT: str = ("bestvideo[height<={height}][format_note!*=?Premium]+bestaudio/"
                         "bestvideo[height<={height}]+bestaudio/best[height<={height}]")
    YTDLP_MAX_RETRIES: int = 5  # More retries for reliability
    YTDLP_RETRY_BASE_DELAY: float = 1.0  # Faster retry

    # --- API authentication & rate limiting ---
    API_KEY: str = ""                     # when set, X-API-Key required on all API routes
    REQUESTS_PER_MINUTE: int = 0          # 0 = disabled

    # --- Cloud AI providers (opt-in, ₹0 default) ---
    FREE_TIER_MODELS: str = ""  # exact provider/model pairs explicitly verified by owner
    CLOUD_AI_ENABLED: bool = False               # global kill switch
    DAILY_BUDGET_INR: float = 0.0
    MONTHLY_BUDGET_INR: float = 0.0
    PER_REQUEST_MAX_TOKENS: int = 512
    DAILY_REQUEST_LIMIT: int = 0
    MONTHLY_REQUEST_LIMIT: int = 0

    DEEPSEEK_ENABLED: bool = False
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_MODEL: str = "deepseek-chat"
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"

    NVIDIA_ENABLED: bool = False
    NVIDIA_API_KEY: str = ""
    NVIDIA_MODEL: str = "nemotron-3-ultra"
    NVIDIA_BASE_URL: str = "https://integrate.api.nvidia.com/v1"

    GEMINI_ENABLED: bool = False
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-1.5-flash"
    GEMINI_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache
def get_settings() -> Settings:
    return Settings()
