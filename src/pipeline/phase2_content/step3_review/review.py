"""Step 3: automated checks on every built segment, then Gate 2 (a person watches and approves).

Approve -> done. Otherwise notes per segment -> those segments are rebuilt, checked, and Gate 2 runs again.
"""

import json
from pathlib import Path

from langgraph.types import interrupt

from pipeline.core.config import load_config
from pipeline.core.files import read_text, write_text
from pipeline.core.logging import log_event, logged_node, now_iso
from pipeline.core.state import CheckResult, GateDecision, PipelineState, SegmentScript, SubtitleLine
from pipeline.phase2_content.utils import gate2_summary, review_sheet, run_all


@logged_node("checks")
def checks_node(state: PipelineState) -> dict:
    cfg = load_config()
    results: list[CheckResult] = []
    for build in state.builds:
        if build.status != "ok":
            results.append(CheckResult(segment=build.number, check="build", status="failed",
                                       messages=[build.error or "build failed"]))
            continue
        seg_dir = Path(build.dir)
        script = SegmentScript.model_validate_json(read_text(seg_dir / "script.json"))
        timing = json.loads(read_text(seg_dir / "timing.json"))
        subtitles = [SubtitleLine(**s) for s in timing["subtitles"]]
        results.extend(run_all(build.number, script, subtitles, cfg))

    out = Path(state.out_dir) / "review"
    write_text(out / "checks.json", json.dumps([r.model_dump() for r in results], indent=2))
    write_text(out / "review-sheet.md", review_sheet(state, results))
    log_event(state.log_path, "checks", "results", "ok",
              failed=[f"{r.segment}:{r.check}" for r in results if r.status == "failed"])
    return {"checks": results}


@logged_node("gate2")
def gate2_node(state: PipelineState) -> dict:
    answer = interrupt(gate2_summary(state))
    notes = {int(k): v for k, v in (answer.get("segment_notes") or {}).items()}
    decision = GateDecision(approved=bool(answer.get("approved")) and not notes,
                            notes=answer.get("notes", ""), segment_notes=notes, decided_at=now_iso())
    write_text(Path(state.out_dir) / "review" / "gate2.json", json.dumps(decision.model_dump(), indent=2))
    log_event(state.log_path, "gate2", "decision", "ok", approved=decision.approved,
              rebuild=sorted(notes))
    return {"gate2": decision, "rebuild_notes": notes}
