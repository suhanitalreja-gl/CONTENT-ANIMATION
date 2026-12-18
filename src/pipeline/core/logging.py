"""JSON-lines run log: one file per run, one line per event, every line timestamped."""

import functools
import json
import threading
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path


_WRITE_LOCK = threading.Lock()  # parallel graph nodes log from different threads


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def log_event(log_path: str | Path, node: str, event: str, status: str, **fields) -> None:
    record = {"ts": now_iso(), "node": node, "event": event, "status": status, **fields}
    path = Path(log_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, default=str, ensure_ascii=False) + "\n"
    with _WRITE_LOCK, path.open("a", encoding="utf-8") as fh:
        fh.write(line)
    if status == "failed":
        print(f"[{record['ts']}] FAILED {node}.{event}: {fields.get('error', '')}")


def logged_node(name: str):
    """Wrap a graph node: log start, success (with duration) and failure (with traceback).

    A failure is re-raised, so the checkpointer keeps the last good state and the run
    can be resumed from this node.
    """

    def decorate(fn):
        @functools.wraps(fn)
        def wrapper(state, *args, **kwargs):
            log_path = _log_path_of(state)
            start = time.monotonic()
            if log_path:
                log_event(log_path, name, "node", "started")
            try:
                result = fn(state, *args, **kwargs)
            except Exception as exc:  # noqa: BLE001 - logged and re-raised
                if log_path and not _is_interrupt(exc):
                    log_event(
                        log_path, name, "node", "failed",
                        error=f"{type(exc).__name__}: {exc}",
                        traceback=traceback.format_exc(limit=8),
                        seconds=round(time.monotonic() - start, 2),
                    )
                raise
            if log_path:
                log_event(log_path, name, "node", "ok", seconds=round(time.monotonic() - start, 2))
            return result

        return wrapper

    return decorate


def _log_path_of(state) -> str:
    if isinstance(state, dict):
        return state.get("log_path", "")
    return getattr(state, "log_path", "")


def _is_interrupt(exc: Exception) -> bool:
    # LangGraph's interrupt() works by raising; it is not a failure.
    return type(exc).__name__ in {"GraphInterrupt", "NodeInterrupt", "Interrupt"}
