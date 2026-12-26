"""In-memory sliding-window limiter. State is per process."""

import time
from collections import deque
from collections.abc import Callable
from threading import Lock

MAX_KEYS = 10_000


class RateLimiter:
    def __init__(self, limit: int, window: float, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.window = window
        self.clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = Lock()

    def hit(self, key: str) -> int:
        """Record an attempt. Returns 0 if allowed, else the seconds to wait."""
        now = self.clock()
        with self._lock:
            if len(self._hits) >= MAX_KEYS:
                self._hits = {k: h for k, h in self._hits.items() if h[-1] > now - self.window}
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return int(hits[0] + self.window - now) + 1
            hits.append(now)
            return 0

    def undo(self, key: str) -> None:
        """Forget the latest attempt, so successes do not count."""
        with self._lock:
            if hits := self._hits.get(key):
                hits.pop()
            if not hits:
                self._hits.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


login_by_account = RateLimiter(limit=5, window=300)
login_by_ip = RateLimiter(limit=30, window=300)
# No email is checked, so this is what stops one visitor from making accounts without end.
signup_by_ip = RateLimiter(limit=20, window=3600)
# Separate from the login limit: whoever forgot the password has often just used that up.
reset_by_ip = RateLimiter(limit=10, window=300)
# A guest needs no email, so new ones are limited per visitor and in total.
guest_by_ip = RateLimiter(limit=10, window=3600)
guest_total = RateLimiter(limit=100, window=3600)
# Every attack of the public page makes a user and up to five calls. All seven, three times.
attack_by_ip = RateLimiter(limit=21, window=600)
attack_total = RateLimiter(limit=140, window=3600)
# Apps register themselves without a login. A hosted assistant does so for all of its users.
oauth_client_by_ip = RateLimiter(limit=60, window=3600)
oauth_client_total = RateLimiter(limit=200, window=3600)
oauth_request_by_ip = RateLimiter(limit=60, window=600)
