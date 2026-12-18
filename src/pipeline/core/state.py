"""Pipeline state: Pydantic models carried through the LangGraph graph."""

import operator
from typing import Annotated, Literal

from pydantic import BaseModel, Field

Status = Literal["ok", "failed", "skipped"]


class WeekInputs(BaseModel):
    program_name: str
    week_number: int
    week_name: str
    week_label: str  # the raw "Week" cell
    learning_outcomes: str
    conceptual_topics: str
    tools: str
    seed_material: str
    today: str
    product_window: str


class ResearchBrief(BaseModel):
    provider: str
    model: str
    status: Status
    path: str | None = None
    cost_usd: float | None = None
    error: str | None = None


class Knowledge(BaseModel):
    path: str
    sha256: str
    providers: list[str]


class ScenePlan(BaseModel):
    kind: str = Field(description="Scene kind, e.g. cover, agenda, definition, process, comparison, summary")
    idea: str = Field(description="The one visual idea of this scene")


class SegmentPlanItem(BaseModel):
    number: int
    title: str
    goal: str
    topics: list[str]
    outcomes: list[str]
    scenes: list[ScenePlan]
    est_minutes: float


class SegmentPlan(BaseModel):
    summary: str
    segments: list[SegmentPlanItem]


class GateDecision(BaseModel):
    approved: bool
    notes: str = ""
    # Gate 2 only: notes per segment number that needs a rebuild.
    segment_notes: dict[int, str] = Field(default_factory=dict)
    decided_at: str


class SegmentBuild(BaseModel):
    number: int
    status: Status
    dir: str | None = None
    html_path: str | None = None
    script_path: str | None = None
    srt_path: str | None = None
    audio_path: str | None = None
    knowledge_sha256: str | None = None
    error: str | None = None


class CheckResult(BaseModel):
    segment: int
    check: str
    status: Status
    messages: list[str] = Field(default_factory=list)


# ---- segment script, voice timing and subtitles ----

class SceneScript(BaseModel):
    kind: str = Field(description="Scene kind: cover, agenda, definition, process, comparison, number, summary, ...")
    title: str
    narration: str = Field(description="What the voice says in this scene, as plain sentences")
    stage_html: str = Field(
        description="HTML for the 1920x1080 stage of this scene. Positioned elements only, "
        "each visual element carries a data-el attribute. No scripts."
    )


class SegmentScript(BaseModel):
    title: str
    tagline: str
    scenes: list[SceneScript]


class WordTiming(BaseModel):
    text: str
    start: float  # seconds from the start of the scene's audio
    end: float


class SceneAudio(BaseModel):
    index: int
    path: str
    duration: float
    words: list[WordTiming]


class SubtitleLine(BaseModel):
    scene: int
    text: str
    start: float  # seconds from the start of the segment
    end: float


def merge_by_key(key: str):
    """Reducer: newer items replace older items with the same key."""

    def _merge(old: list, new: list) -> list:
        merged = {getattr(item, key): item for item in old}
        merged.update({getattr(item, key): item for item in new})
        return list(merged.values())

    return _merge


class PipelineState(BaseModel):
    # Run identity
    excel_path: str
    week: int
    run_id: str
    out_dir: str = ""
    log_path: str = ""

    # Phase 1
    inputs: WeekInputs | None = None
    research_prompt_path: str | None = None
    briefs: Annotated[list[ResearchBrief], merge_by_key("provider")] = Field(default_factory=list)
    knowledge: Knowledge | None = None

    # Phase 2
    segment_plan: SegmentPlan | None = None
    gate1: GateDecision | None = None
    gate1_feedback: Annotated[list[str], operator.add] = Field(default_factory=list)
    builds: Annotated[list[SegmentBuild], merge_by_key("number")] = Field(default_factory=list)
    rebuild_notes: dict[int, str] = Field(default_factory=dict)
    checks: list[CheckResult] = Field(default_factory=list)
    gate2: GateDecision | None = None
