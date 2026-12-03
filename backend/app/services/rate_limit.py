"""Simple in-memory attempt limiter for login, reset and code regeneration.

Counts failed attempts per key (for example an email address) in a sliding window. It lives in
process memory, which suits the single-process local app. Multiple workers would need a shared
store such as Redis.
"""

from __future__ import annotations

import time


class AttemptLimiter:
    def __init__(self, max_failures: int, window_seconds: int) -> None:
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._failures: dict[str, list[float]] = {}

    def _recent(self, key: str) -> list[float]:
        cutoff = time.monotonic() - self.window_seconds
        recent = [t for t in self._failures.get(key, []) if t > cutoff]
        if recent:
            self._failures[key] = recent
        else:
            self._failures.pop(key, None)
        return recent

    def is_blocked(self, key: str) -> bool:
        return len(self._recent(key)) >= self.max_failures

    def record_failure(self, key: str) -> None:
        self._failures.setdefault(key, []).append(time.monotonic())

    def clear(self, key: str) -> None:
        self._failures.pop(key, None)

    def retry_after_minutes(self) -> int:
        return max(1, self.window_seconds // 60)


login_limiter = AttemptLimiter(max_failures=5, window_seconds=15 * 60)
reset_limiter = AttemptLimiter(max_failures=5, window_seconds=15 * 60)
