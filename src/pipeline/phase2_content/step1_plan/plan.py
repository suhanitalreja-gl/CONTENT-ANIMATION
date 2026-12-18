"""Step 1: KNOWLEDGE + planning prompt -> segment plan, then Gate 1 (a person reviews it in the terminal).

Approve -> segments are built. Reject with notes -> the plan is regenerated with the notes.
"""

import json
import re
from pathlib import Path

from langgraph.types import interrupt

from pipeline.core import llm
from pipeline.core.config import load_config
from pipeline.core.files import fill_template, load_prompt, read_text, write_text
from pipeline.core.logging import log_event, logged_node, now_iso
from pipeline.core.retry import retry_settings, with_retry
from pipeline.core.state import GateDecision, PipelineState, SegmentPlan
from pipeline.phase2_content.utils import gate1_summary, render_plan_markdown

_HTML_COMMENT = re.compile(r"<!--.*?-->\s*", re.DOTALL)


def build_plan_prompt(state: PipelineState) -> str:
    i = state.inputs
    notes = "\n".join(f"- {n}" for n in state.gate1_feedback) or "(none)"
    return fill_template(_HTML_COMMENT.sub("", load_prompt(__file__)), {
        "PROGRAM": i.program_name,
        "WEEK": i.week_label,
        "LEARNING_OUTCOMES": i.learning_outcomes,
        "CONCEPTUAL_TOPICS": i.conceptual_topics,
        "TOOLS": i.tools,
        "SEED_MATERIAL": i.seed_material,
        "KNOWLEDGE": read_text(state.knowledge.path),
        "REVIEW_NOTES": notes,
    })


@logged_node("segment_plan")
def segment_plan_node(state: PipelineState) -> dict:
    cfg = load_config()
    model = cfg["models"]["segment_plan"]
    prompt = build_plan_prompt(state)
    plan, meta = with_retry(
        lambda: llm.generate_structured(prompt, model, SegmentPlan, cfg),
        label="segment_plan", log_path=state.log_path, **retry_settings(cfg),
    )
    plan_dir = Path(state.out_dir) / "plan"
    write_text(plan_dir / "segment-plan.json", json.dumps(plan.model_dump(), indent=2, ensure_ascii=False))
    md_path = write_text(plan_dir / "segment-plan.md", render_plan_markdown(plan, state.inputs.week_label))
    log_event(state.log_path, "segment_plan", "plan", "ok", path=md_path,
              segments=len(plan.segments), cost_usd=meta.cost_usd)
    return {"segment_plan": plan, "gate1": None}


@logged_node("gate1")
def gate1_node(state: PipelineState) -> dict:
    answer = interrupt(gate1_summary(state))  # resumed by the CLI with {"approved": bool, "notes": str}
    decision = GateDecision(approved=bool(answer.get("approved")), notes=answer.get("notes", ""),
                            decided_at=now_iso())
    write_text(Path(state.out_dir) / "plan" / "gate1.json", json.dumps(decision.model_dump(), indent=2))
    log_event(state.log_path, "gate1", "decision", "ok", approved=decision.approved, notes=decision.notes)
    update: dict = {"gate1": decision}
    if not decision.approved:
        update["gate1_feedback"] = [decision.notes or "Reviewer rejected the plan without notes."]
    return update
