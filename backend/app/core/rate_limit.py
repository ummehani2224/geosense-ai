from collections import defaultdict, deque
import threading
import time

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.time()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please retry after a short pause.",
                )
            bucket.append(now)


rate_limiter = SlidingWindowRateLimiter()


def enforce_rate_limit(request: Request, scope: str = "default", limit: int | None = None) -> None:
    settings = get_settings()
    if settings.APP_ENV == "test":
        return
    client_ip = request.client.host if request.client else "unknown"
    max_req = limit or settings.RATE_LIMIT_PER_MINUTE
    rate_limiter.check(f"{scope}:{client_ip}", max_req, 60)
