"""Sliding-window rate limiter.

State lives in this process's memory: it resets on restart and is not shared between
several server processes. Move it to Redis before running more than one.
"""

import threading
import time
from collections import deque


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float, max_keys: int = 10_000) -> None:
        self.limit = limit
        self.window = window_seconds
        self.max_keys = max_keys
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            if key not in self._hits and len(self._hits) >= self.max_keys:
                self._prune(now)
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True

    def forget(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def _prune(self, now: float) -> None:
        stale = [k for k, h in self._hits.items() if not h or now - h[-1] >= self.window]
        for key in stale:
            del self._hits[key]
        # Still full: drop the oldest keys so memory stays bounded.
        while len(self._hits) >= self.max_keys:
            del self._hits[next(iter(self._hits))]


login_limiter = RateLimiter(limit=5, window_seconds=300)
# Caps attempts from one address across many different emails.
ip_limiter = RateLimiter(limit=30, window_seconds=300)
register_limiter = RateLimiter(limit=10, window_seconds=3600)
upload_limiter = RateLimiter(limit=30, window_seconds=600)
profile_limiter = RateLimiter(limit=30, window_seconds=600)
analytics_limiter = RateLimiter(limit=120, window_seconds=600)
# A question can run several tools, so fewer are allowed.
agent_limiter = RateLimiter(limit=60, window_seconds=600)
# Training is the most expensive thing a user can ask for.
training_limiter = RateLimiter(limit=40, window_seconds=600)
# Building a file takes a moment, so downloads and new reports are counted together.
report_limiter = RateLimiter(limit=60, window_seconds=600)
