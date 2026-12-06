"""Sliding-window rate limiter keyed by client (in memory; one API process)."""

from __future__ import annotations

import time
from collections import defaultdict, deque


class RateLimiter:
    """Allow at most ``max_requests`` per ``window_s`` seconds for each key."""

    def __init__(self, max_requests: int, window_s: float) -> None:
        self.max, self.window = max_requests, window_s
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def exhausted(self, key: str) -> bool:
        """True if ``key`` has used its quota in the current window (does not record a hit)."""
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        return len(q) >= self.max

    def record(self, key: str) -> None:
        """Count one hit for ``key`` without checking the quota."""
        self.hits[key].append(time.monotonic())

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.max:
            return False
        q.append(now)
        return True
