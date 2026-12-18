"""Stage 1.4: reconcile the research briefs into the KNOWLEDGE document."""

import re

from pipeline.core import llm
from pipeline.core.config import load_config
from pipeline.core.files import fill_template, load_prompt, read_text, sha256_text, write_text
from pipeline.core.logging import log_event, logged_node
from pipeline.core.retry import retry_settings, with_retry
from pipeline.core.state import Knowledge, PipelineState, ResearchBrief, WeekInputs
from pipeline.phase1_knowledge.utils import knowledge_path

_HTML_COMMENT = re.compile(r"<!--.*?-->\s*", re.DOTALL)


def build_reconcile_prompt(inputs: WeekInputs, briefs: list[ResearchBrief]) -> str:
    template = _HTML_COMMENT.sub("", load_prompt(__file__))
    ok = [b for b in briefs if b.status == "ok"]
    joined = "\n\n".join(
        f"=== BRIEF: {b.provider} ({b.model}) ===\n\n{read_text(b.path)}" for b in ok
    )
    return fill_template(template, {
        "PROGRAM": inputs.program_name,
        "WEEK": inputs.week_label,
        "LEARNING_OUTCOMES": inputs.learning_outcomes,
        "CONCEPTUAL_TOPICS": inputs.conceptual_topics,
        "TOOLS": inputs.tools,
        "TODAY": inputs.today,
        "PRODUCT_WINDOW": inputs.product_window,
        "PROVIDERS": ", ".join(b.provider for b in ok),
        "BRIEFS": joined,
    })


def reconcile(inputs: WeekInputs, briefs: list[ResearchBrief], out_dir: str, log_path: str) -> Knowledge:
    cfg = load_config()
    model = cfg["models"]["reconcile"]
    prompt = build_reconcile_prompt(inputs, briefs)
    result = with_retry(lambda: llm.generate(prompt, model, cfg), label="reconcile",
                        log_path=log_path, **retry_settings(cfg))
    if not result.text.strip():
        raise ValueError("Reconciliation returned an empty document")
    path = write_text(knowledge_path(out_dir), result.text)
    log_event(log_path, "reconcile", "knowledge", "ok", path=path, model=model, cost_usd=result.cost_usd)
    return Knowledge(path=path, sha256=sha256_text(result.text),
                     providers=[b.provider for b in briefs if b.status == "ok"])


@logged_node("reconcile")
def reconcile_node(state: PipelineState) -> dict:
    return {"knowledge": reconcile(state.inputs, state.briefs, state.out_dir, state.log_path)}
