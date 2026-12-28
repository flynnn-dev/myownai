"""RetryPolicy: idempotency-aware retry guard so mutating actions are never blindly repeated."""
from __future__ import annotations

import threading
import time
from typing import Any

RETRYABLE_CLASSES = frozenset({"transient_network", "rate_limit", "timeout"})


class RetryPolicy:
    def __init__(self, max_retries: int = 2) -> None:
        self.max_retries = max(0, int(max_retries))
        self._lock = threading.Lock()
        self._seen: dict[str, tuple[float, dict[str, Any]]] = {}

    def check_idempotency(self, key: str, *, ttl_s: float = 300.0) -> dict[str, Any] | None:
        if not key:
            return None
        with self._lock:
            hit = self._seen.get(key)
            if hit and (time.time() - hit[0]) <= ttl_s:
                return hit[1]
            return None

    def record(self, key: str, result: dict[str, Any]) -> None:
        if not key:
            return
        with self._lock:
            self._seen[key] = (time.time(), result)
            if len(self._seen) > 256:
                oldest = next(iter(self._seen))
                self._seen.pop(oldest, None)

    def should_retry(self, failure_class: str, attempt: int, *, idempotent: bool) -> bool:
        if not idempotent:
            return False
        if attempt >= self.max_retries:
            return False
        return failure_class in RETRYABLE_CLASSES


retry_policy = RetryPolicy(max_retries=2)
