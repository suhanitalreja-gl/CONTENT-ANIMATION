"""Load settings (config/pipeline.yaml) and API keys (.env)."""

import os
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = REPO_ROOT / "config" / "pipeline.yaml"

# Alternative env names we accept and map onto the names each SDK reads.
_KEY_ALIASES = {
    "OPENAI_API_KEY": ["OPEN_AI_API_KEY"],
    "GEMINI_API_KEY": ["GOOGLE_API_KEY"],
    "ANTHROPIC_API_KEY": [],
}


def load_env(env_path: Path | None = None) -> None:
    load_dotenv(env_path or REPO_ROOT / ".env", override=False)
    for canonical, aliases in _KEY_ALIASES.items():
        if os.environ.get(canonical):
            continue
        for alias in aliases:
            if os.environ.get(alias):
                os.environ[canonical] = os.environ[alias]
                break


@lru_cache(maxsize=4)
def load_config(path: str | None = None) -> dict:
    load_env()
    with open(path or DEFAULT_CONFIG, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def require_key(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing API key {name}. Add it to .env (see .env.example).")
    return value
