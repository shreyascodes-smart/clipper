"""In-memory sliding-window rate limiter.

Tracks request counts per (client, window) and rejects when the per-minute
limit is exceeded. Intended for single-instance deployments; swap for Redis
when scaling horizontally.
"""
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple

from fastapi import Request, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings

settings = get_settings()

# (client_id, window_start) -> deque of request timestamps
_WINDOWS: Dict[Tuple[str, float], Deque[float]] = defaultdict(deque)

# 60-second sliding window
_WINDOW_SECONDS = 60.0


def _client_key(request: Request) -> str:
    api_key = request.headers.get("x-api-key", "")
    if api_key:
        return f"key:{api_key}"
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return f"ip:{forwarded.split(',')[0].strip()}"
    if request.client:
        return f"ip:{request.client.host}"
    return "ip:anon"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Reject requests when the client exceeds REQUESTS_PER_MINUTE."""

    async def dispatch(self, request: Request, call_next):
        limit = settings.REQUESTS_PER_MINUTE
        if limit <= 0:
            return await call_next(request)

        key = _client_key(request)
        now = time.time()
        window_start = now - _WINDOW_SECONDS

        dq = _WINDOWS[(key, int(now // _WINDOW_SECONDS))]
        # purge old entries
        while dq and dq[0] < window_start:
            dq.popleft()

        if len(dq) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded",
                headers={"Retry-After": str(int(_WINDOW_SECONDS))},
            )

        dq.append(now)
        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(max(0, limit - len(dq)))
        return response