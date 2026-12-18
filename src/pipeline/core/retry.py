"""Retry external calls with exponential backoff; every failed attempt is logged."""

import random
import time
from typing import Callable, TypeVar

from pipeline.core.logging import log_event

T = TypeVar("T")


def with_retry(
    fn: Callable[[], T],
    *,
    label: str,
    log_path: str,
    attempts: int = 5,
    base_delay: float = 2.0,
    max_delay: float = 60.0,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            result = fn()
            if attempt > 1:
                log_event(log_path, label, "retry", "ok", attempt=attempt)
            return result
        except Exception as exc:  # noqa: BLE001 - logged, retried, then re-raised
            last_exc = exc
            log_event(
                log_path, label, "attempt", "failed",
                attempt=attempt, of=attempts, error=f"{type(exc).__name__}: {exc}",
            )
            if attempt < attempts:
                delay = min(max_delay, base_delay * 2 ** (attempt - 1)) * (0.5 + random.random() / 2)
                sleep(delay)
    assert last_exc is not None
    raise last_exc


def retry_settings(config: dict) -> dict:
    r = config.get("retry", {})
    return {
        "attempts": r.get("attempts", 5),
        "base_delay": r.get("base_delay_seconds", 2),
        "max_delay": r.get("max_delay_seconds", 60),
    }
