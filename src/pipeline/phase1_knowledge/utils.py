"""Phase 1 helpers: week-cell parsing, output paths, KNOWLEDGE diff and stale-segment detection."""

import difflib
import json
import re
from pathlib import Path

# ---------- intake ----------
_WEEK_RE = re.compile(r"(?i)^\s*(?:week)?\s*(\d+)\s*[:.\-\u2013\u2014]?\s*(.*)$")


def parse_week_cell(value) -> tuple[int, str]:
    """'Week 3: Intro to agents' -> (3, 'Intro to agents')."""
    match = _WEEK_RE.match(str(value or ""))
    if not match:
        raise ValueError(f"Cannot read a week number from Week cell {value!r}")
    return int(match.group(1)), match.group(2).strip()


# ---------- output paths ----------
def brief_path(out_dir: str | Path, provider: str) -> Path:
    return Path(out_dir) / "research" / f"research-brief-{provider}.md"


def knowledge_path(out_dir: str | Path) -> Path:
    return Path(out_dir) / "knowledge" / "knowledge.md"


# ---------- refresh ----------
def diff_knowledge(old: str | None, new: str) -> tuple[bool, str]:
    """Return (changed, unified diff). A first-time KNOWLEDGE counts as changed."""
    if old is None:
        return True, "(no previous KNOWLEDGE: first version)"
    if old == new:
        return False, ""
    diff = difflib.unified_diff(old.splitlines(), new.splitlines(),
                                "knowledge (before)", "knowledge (after)", lineterm="")
    return True, "\n".join(diff)


def find_stale_segments(out_dir: str | Path, current_sha256: str) -> list[int]:
    """A segment is stale when the KNOWLEDGE hash recorded at build time differs from the current one."""
    stale = []
    for build_file in sorted((Path(out_dir) / "segments").glob("segment-*/build.json")):
        info = json.loads(build_file.read_text(encoding="utf-8"))
        if info.get("knowledge_sha256") != current_sha256:
            stale.append(int(info["number"]))
    return stale


def render_report(week_label: str, changed: bool, diff: str, stale: list[int]) -> str:
    lines = [f"# KNOWLEDGE refresh: {week_label}", ""]
    if not changed:
        return "\n".join(lines + ["No change since the last KNOWLEDGE. Nothing to review.", ""])
    lines += ["KNOWLEDGE changed. Review the diff below.", ""]
    if stale:
        lines += ["## Segments built from older KNOWLEDGE (proposed for rebuild)", ""]
        lines += [f"- Segment {n}" for n in stale]
        lines += ["", "To rebuild: run `content-pipeline run` for this week after merging this PR.", ""]
    else:
        lines += ["No built segments depend on the old KNOWLEDGE.", ""]
    lines += ["## Diff", "", "```diff", diff, "```", ""]
    return "\n".join(lines)
