"""Simple in-process sliding-window rate limiter.

Good enough for a single API instance. Phase 8 swaps the backend for Redis so limits are
shared across replicas; the dependency interface stays the same.
"""

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import Request, status

from app.core.errors import AppError


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_seconds: float = 60.0) -> float | None:
        """Record a hit. Returns None if allowed, else seconds until a slot frees up."""
        now = time.monotonic()
        with self._lock:
            bucket = self._hits[key]
            while bucket and now - bucket[0] >= window_seconds:
                bucket.popleft()
            if len(bucket) >= limit:
                return window_seconds - (now - bucket[0])
            bucket.append(now)
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowLimiter()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limit(group: str, limit_getter: Callable[[], int]) -> Callable[[Request], None]:
    def dependency(request: Request) -> None:
        retry_after = limiter.hit(f"{group}:{client_ip(request)}", limit_getter())
        if retry_after is not None:
            raise AppError(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "rate_limited",
                "Too many requests. Please slow down.",
                details={"retry_after_seconds": round(retry_after, 1)},
                headers={"Retry-After": str(max(1, int(retry_after)))},
            )

    return dependency
