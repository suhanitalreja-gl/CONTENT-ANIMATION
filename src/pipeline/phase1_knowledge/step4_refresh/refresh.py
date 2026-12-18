"""Refresh run (used by the scheduled GitHub Action): redo research and reconcile for one week.

Writes the new briefs and KNOWLEDGE into the week folder, plus knowledge/refresh-report.md
(diff + stale segments). The Action then opens a pull request with those file changes.
"""

import uuid
from pathlib import Path

from pipeline.core.files import read_text, write_text
from pipeline.core.logging import log_event
from pipeline.core.state import PipelineState
from pipeline.phase1_knowledge.utils import diff_knowledge, find_stale_segments, knowledge_path, render_report


def run_refresh(excel_path: str, week: int) -> Path:
    from pipeline.graph import build_phase1_graph

    run_id = "refresh-" + uuid.uuid4().hex[:8]
    state = PipelineState(excel_path=excel_path, week=week, run_id=run_id)
    result = build_phase1_graph().invoke(state)
    final = PipelineState.model_validate(result)

    kpath = knowledge_path(final.out_dir)
    new_text = read_text(final.knowledge.path)
    old_text = _previous_knowledge(final.out_dir)
    changed, diff = diff_knowledge(old_text, new_text)
    stale = find_stale_segments(final.out_dir, final.knowledge.sha256) if changed else []
    report = write_text(Path(final.out_dir) / "knowledge" / "refresh-report.md",
                        render_report(final.inputs.week_label, changed, diff, stale))
    log_event(final.log_path, "refresh", "report", "ok", changed=changed, stale=stale, path=report)
    print(f"Refresh done. changed={changed} stale_segments={stale} report={report}")
    return kpath


def _previous_knowledge(out_dir: str) -> str | None:
    """The KNOWLEDGE as committed in git (HEAD), since the run has already overwritten the file."""
    import subprocess

    path = knowledge_path(out_dir).as_posix()
    try:
        done = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True, check=True)
        return done.stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
