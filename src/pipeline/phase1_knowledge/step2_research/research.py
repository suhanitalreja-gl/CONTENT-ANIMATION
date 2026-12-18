"""Step 2: build the research prompt from the week's inputs, then run it on every enabled provider.

A provider that still fails after the retries is recorded as failed and the run goes on with
the briefs that succeeded. The run stops only if every provider failed.
"""

import re
from pathlib import Path

from langgraph.types import Send
from pydantic import BaseModel

from pipeline.core import llm
from pipeline.core.config import load_config
from pipeline.core.files import fill_template, load_prompt, read_text, write_text
from pipeline.core.logging import log_event, logged_node
from pipeline.core.retry import retry_settings, with_retry
from pipeline.core.state import PipelineState, ResearchBrief, WeekInputs
from pipeline.phase1_knowledge.utils import brief_path

_HTML_COMMENT = re.compile(r"<!--.*?-->\s*", re.DOTALL)


def build_research_prompt(inputs: WeekInputs, template: str | None = None) -> str:
    template = _HTML_COMMENT.sub("", template or load_prompt(__file__))
    return fill_template(template, {
        "PROGRAM": inputs.program_name,
        "WEEK": inputs.week_label,
        "LEARNING_OUTCOMES": inputs.learning_outcomes,
        "CONCEPTUAL_TOPICS": inputs.conceptual_topics,
        "TOOLS": inputs.tools,
        "SEED_MATERIAL": inputs.seed_material,
        "TODAY": inputs.today,
        "PRODUCT_WINDOW": inputs.product_window,
    })


@logged_node("research_prompt")
def research_prompt_node(state: PipelineState) -> dict:
    prompt = build_research_prompt(state.inputs)
    path = write_text(Path(state.out_dir) / "research" / "research-prompt.md", prompt)
    return {"research_prompt_path": path}


class ResearchTask(BaseModel):
    provider: str
    prompt_path: str
    out_dir: str
    log_path: str


def enabled_providers(cfg: dict) -> list[str]:
    providers = cfg["research"]["providers"]
    return [name for name, p in providers.items() if p.get("enabled", True)]


def run_one(task: ResearchTask, cfg: dict) -> ResearchBrief:
    settings = cfg["research"]["providers"][task.provider]
    model = settings["model"]
    call = llm.RESEARCH_PROVIDERS[task.provider]
    prompt = read_text(task.prompt_path)
    label = f"research.{task.provider}"
    try:
        result = with_retry(lambda: call(prompt, settings, cfg), label=label,
                            log_path=task.log_path, **retry_settings(cfg))
        if not result.text.strip():
            raise ValueError("provider returned an empty brief")
    except Exception as exc:  # noqa: BLE001 - recorded; the run continues without this brief
        log_event(task.log_path, label, "brief", "failed", model=model, error=f"{type(exc).__name__}: {exc}")
        return ResearchBrief(provider=task.provider, model=model, status="failed", error=str(exc))

    path = write_text(brief_path(task.out_dir, task.provider), result.text)
    target = cfg["research"].get("cost_target_usd")
    over = result.cost_usd is not None and target is not None and result.cost_usd > target
    log_event(
        task.log_path, label, "brief", "ok", model=model, path=path,
        input_tokens=result.input_tokens, output_tokens=result.output_tokens,
        searches=result.searches, cost_usd=result.cost_usd, stop_reason=result.stop_reason,
    )
    if over:
        log_event(task.log_path, label, "cost", "warning",
                  cost_usd=result.cost_usd, target_usd=target, note="call exceeded the per-call cost target")
    return ResearchBrief(provider=task.provider, model=model, status="ok", path=path, cost_usd=result.cost_usd)


def fan_out_research(state: PipelineState) -> list[Send]:
    cfg = load_config()
    return [
        Send("research", ResearchTask(
            provider=name, prompt_path=state.research_prompt_path,
            out_dir=state.out_dir, log_path=state.log_path,
        ))
        for name in enabled_providers(cfg)
    ]


def research_node(task: ResearchTask) -> dict:
    return {"briefs": [run_one(task, load_config())]}


@logged_node("research_gather")
def research_gather_node(state: PipelineState) -> dict:
    ok = [b for b in state.briefs if b.status == "ok"]
    failed = [b.provider for b in state.briefs if b.status != "ok"]
    log_event(state.log_path, "research_gather", "summary", "ok" if ok else "failed",
              succeeded=[b.provider for b in ok], failed=failed)
    if not ok:
        raise RuntimeError(f"Every research provider failed: {failed}. See the run log.")
    return {}
