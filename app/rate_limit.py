from collections import deque
from threading import Lock
import time


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._attempts: dict[str, deque[float]] = {}
        self._lock = Lock()

    def _prune(self, key: str, window_seconds: int, now: float) -> deque[float]:
        bucket = self._attempts.setdefault(key, deque())
        cutoff = now - window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if not bucket:
            self._attempts.pop(key, None)
            bucket = deque()
            self._attempts[key] = bucket
        return bucket

    def is_limited(self, key: str, *, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        with self._lock:
            bucket = self._attempts.get(key)
            if not bucket:
                return False
            cutoff = now - window_seconds
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if not bucket:
                self._attempts.pop(key, None)
                return False
            return len(bucket) >= limit

    def record_failure(self, key: str, *, window_seconds: int) -> None:
        now = time.monotonic()
        with self._lock:
            bucket = self._attempts.setdefault(key, deque())
            bucket.append(now)
            cutoff = now - window_seconds
            while bucket and bucket[0] < cutoff:
                bucket.popleft()

    def reset(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)


login_rate_limiter = SlidingWindowRateLimiter()
