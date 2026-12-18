"""SQLite checkpointer: a failed or paused run resumes from the last completed node."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from pydantic import BaseModel

from pipeline.core import state as state_module
from pipeline.core.config import REPO_ROOT

DB_PATH = REPO_ROOT / ".pipeline" / "checkpoints.sqlite"


def state_serializer() -> JsonPlusSerializer:
    """Allow our own Pydantic state models to be restored from a checkpoint."""
    models = [(m.__module__, name) for name, m in vars(state_module).items()
              if isinstance(m, type) and issubclass(m, BaseModel) and m.__module__ == state_module.__name__]
    return JsonPlusSerializer(allowed_msgpack_modules=models)


@contextmanager
def open_checkpointer(db_path: Path = DB_PATH) -> Iterator[SqliteSaver]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    try:
        yield SqliteSaver(conn, serde=state_serializer())
    finally:
        conn.close()
