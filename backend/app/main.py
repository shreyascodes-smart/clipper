"""Clippers Tool — FastAPI application factory."""
# Patch av.open to strip unsupported metadata_errors kwarg (PyAV compatibility with faster-whisper)
try:
    import av as _av_module
    _orig_av_open = _av_module.open
    def _patched_av_open(*args, **kwargs):
        kwargs.pop("metadata_errors", None)
        return _orig_av_open(*args, **kwargs)
    _av_module.open = _patched_av_open
except Exception:
    pass

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import projects, analysis, clips, jobs, settings as settings_router, system
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.auth import APIKeyAuthMiddleware
from app.core.rate_limit import RateLimitMiddleware
from app.db.session import init_db
from app.worker import start_worker, stop_worker

setup_logging()
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await start_worker()
    yield
    await stop_worker()


app = FastAPI(title="Clippers Tool", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(APIKeyAuthMiddleware)

app.include_router(projects.router, prefix="/api")
app.include_router(analysis.router, prefix="/api")
app.include_router(clips.router, prefix="/api")
app.include_router(jobs.router, prefix="/api")
app.include_router(settings_router.router, prefix="/api")
app.include_router(system.router, prefix="/api")

# Serve project assets (clips, thumbnails, transcripts) for previews/downloads
app.mount("/api/data", StaticFiles(directory=settings.DATA_DIR), name="data")


@app.get("/health")
async def health():
    return {"status": "ok"}

