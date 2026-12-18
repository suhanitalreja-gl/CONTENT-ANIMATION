"""Step 2: build one segment: script -> voice -> SRT -> HTML. Segments run in parallel."""

import json
import re

from langgraph.types import Send
from pydantic import BaseModel

from pipeline.core import llm
from pipeline.core.config import load_config
from pipeline.core.files import fill_template, load_prompt, read_text, segment_dir, write_text
from pipeline.core.logging import log_event, logged_node
from pipeline.core.retry import retry_settings, with_retry
from pipeline.core.skills import load_skills
from pipeline.core.state import PipelineState, SegmentBuild, SegmentPlanItem, SegmentScript
from pipeline.phase2_content.utils import (
    build_html, build_subtitles, render_segment_plan, script_markdown, to_srt, voice_scene,
)

_HTML_COMMENT = re.compile(r"<!--.*?-->\s*", re.DOTALL)


def build_script_prompt(state: PipelineState, item: SegmentPlanItem) -> str:
    notes = state.rebuild_notes.get(item.number, "")
    return fill_template(_HTML_COMMENT.sub("", load_prompt(__file__)), {
        "PROGRAM": state.inputs.program_name,
        "WEEK": state.inputs.week_label,
        "SEGMENT_NUMBER": str(item.number),
        "SEGMENT_PLAN": render_segment_plan(item),
        "SKILLS": load_skills() or "(no skills files added yet)",
        "KNOWLEDGE": read_text(state.knowledge.path),
        "REVIEW_NOTES": notes or "(none)",
    })


def write_script(state: PipelineState, item: SegmentPlanItem) -> SegmentScript:
    cfg = load_config()
    prompt = build_script_prompt(state, item)
    script, _ = with_retry(
        lambda: llm.generate_structured(prompt, cfg["models"]["script"], SegmentScript, cfg),
        label=f"script.segment-{item.number}", log_path=state.log_path, **retry_settings(cfg),
    )
    if not script.scenes:
        raise ValueError(f"Segment {item.number}: the model returned no scenes")
    return script


class BuildTask(BaseModel):
    state: PipelineState
    item: SegmentPlanItem


def build_one(state: PipelineState, item: SegmentPlanItem) -> SegmentBuild:
    cfg = load_config()
    out = segment_dir(state.out_dir, item.number)
    label = f"build.segment-{item.number}"
    try:
        script = write_script(state, item)
        write_text(out / "script.json", json.dumps(script.model_dump(), indent=2, ensure_ascii=False))
        script_path = write_text(out / "script.md", script_markdown(script))

        audios = [
            with_retry(lambda i=i, sc=sc: voice_scene(i, sc.narration, out / "audio", cfg["voice"]),
                       label=f"voice.segment-{item.number}.scene-{i}", log_path=state.log_path,
                       **retry_settings(cfg))
            for i, sc in enumerate(script.scenes, 1)
        ]
        subtitles = build_subtitles(audios, cfg["subtitles"]["max_chars_per_line"])
        write_text(out / "timing.json", json.dumps(
            {"audios": [a.model_dump() for a in audios], "subtitles": [s.model_dump() for s in subtitles]},
            indent=2))
        srt_path = write_text(out / "captions.srt", to_srt(subtitles))
        html_path = write_text(out / "video.html", build_html(script, audios, subtitles))
        # Recorded so the scheduled refresh can tell which KNOWLEDGE this segment was built from.
        write_text(out / "build.json", json.dumps(
            {"number": item.number, "knowledge_sha256": state.knowledge.sha256}, indent=2))
    except Exception as exc:  # noqa: BLE001 - recorded; other segments still build
        log_event(state.log_path, label, "segment", "failed", error=f"{type(exc).__name__}: {exc}")
        return SegmentBuild(number=item.number, status="failed", error=str(exc))

    log_event(state.log_path, label, "segment", "ok", html=html_path, scenes=len(script.scenes))
    return SegmentBuild(number=item.number, status="ok", dir=str(out), html_path=html_path,
                        script_path=script_path, srt_path=srt_path,
                        audio_path=str(out / "audio"), knowledge_sha256=state.knowledge.sha256)


def fan_out_builds(state: PipelineState) -> list[Send]:
    """First build: every segment. After Gate 2: only the segments with review notes."""
    wanted = set(state.rebuild_notes) or {s.number for s in state.segment_plan.segments}
    return [Send("build_segment", BuildTask(state=state, item=s))
            for s in state.segment_plan.segments if s.number in wanted]


def build_segment_node(task: BuildTask) -> dict:
    return {"builds": [build_one(task.state, task.item)]}


@logged_node("build_gather")
def build_gather_node(state: PipelineState) -> dict:
    failed = [b.number for b in state.builds if b.status != "ok"]
    log_event(state.log_path, "build_gather", "summary", "failed" if failed else "ok", failed=failed)
    return {}
