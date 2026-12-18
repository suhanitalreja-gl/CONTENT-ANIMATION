"""Small file helpers: templates, slugs, run paths, hashing."""

import hashlib
import re
from pathlib import Path

_PLACEHOLDER = re.compile(r"\{\{\s*([A-Z0-9_]+)\s*\}\}")


def fill_template(template: str, values: dict[str, str]) -> str:
    """Replace {{KEY}} placeholders. Fails if any placeholder is left unfilled."""

    def sub(match: re.Match) -> str:
        key = match.group(1)
        if key not in values:
            raise KeyError(f"Template placeholder {{{{{key}}}}} has no value")
        return str(values[key])

    return _PLACEHOLDER.sub(sub, template)


def slugify(text: str, max_len: int = 60) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:max_len].rstrip("-") or "untitled"


def week_dir(output_root: str | Path, program_name: str, week_number: int, week_name: str) -> Path:
    return Path(output_root) / slugify(program_name) / f"week-{week_number}-{slugify(week_name)}"


def segment_dir(out_dir: str | Path, number: int) -> Path:
    return Path(out_dir) / "segments" / f"segment-{number:02d}"


def write_text(path: str | Path, text: str) -> str:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return str(p)


def read_text(path: str | Path) -> str:
    return Path(path).read_text(encoding="utf-8")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_prompt(module_file: str, name: str = "template.md") -> str:
    """Read a prompt template that sits next to the stage module."""
    return read_text(Path(module_file).with_name(name))
