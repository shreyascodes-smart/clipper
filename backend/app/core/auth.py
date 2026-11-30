"""API-key authentication for the Clippers Tool backend.

When settings.API_KEY is non-empty, all state-changing / data routes require
the ``X-API-Key`` header to match. Health, OpenAPI docs, and the static
data mount are left open so the frontend / monitoring can still work.
"""
from fastapi import Request, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.core.config import get_settings

settings = get_settings()

# Paths that do not require authentication (prefixes).
PUBLIC_PATHS = (
    "/health",
    "/docs",
    "/openapi.json",
    "/api/data",
    "/favicon.ico",
)


def _is_public(path: str) -> bool:
    return any(path.startswith(p) for p in PUBLIC_PATHS)


class APIKeyAuthMiddleware(BaseHTTPMiddleware):
    """Reject requests missing a valid API key when API_KEY is configured."""

    async def dispatch(self, request: Request, call_next):
        if settings.API_KEY and not _is_public(request.url.path):
            provided = request.headers.get("x-api-key", "")
            if not provided or provided != settings.API_KEY:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or missing API key",
                )
        return await call_next(request)