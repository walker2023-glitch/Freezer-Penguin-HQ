"""In-memory sliding-window rate limits for auth and expensive routes."""

import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.models import DBUser


_lock = threading.Lock()
_hits: dict[str, deque[float]] = defaultdict(deque)


def reset_rate_limits() -> None:
    """Clear recorded hits. Tests call this between cases."""
    with _lock:
        _hits.clear()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _limit_from_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return max(1, int(raw))


def _check(key: str, limit: int, window_seconds: int) -> None:
    now = time.monotonic()
    cutoff = now - window_seconds
    with _lock:
        bucket = _hits[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(window_seconds - (now - bucket[0])) + 1)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please retry later.",
                headers={"Retry-After": str(retry_after)},
            )
        bucket.append(now)


def enforce_auth_rate_limit(request: Request) -> None:
    limit = _limit_from_env("AUTH_RATE_LIMIT", 10)
    window = _limit_from_env("AUTH_RATE_WINDOW_SECONDS", 60)
    _check(f"auth:{client_ip(request)}", limit, window)


def enforce_expensive_rate_limit(request: Request, user: DBUser | None) -> None:
    limit = _limit_from_env("AI_RATE_LIMIT", 20)
    window = _limit_from_env("AI_RATE_WINDOW_SECONDS", 3600)
    identity = f"user:{user.user_id}" if user is not None else f"ip:{client_ip(request)}"
    _check(f"ai:{identity}", limit, window)
