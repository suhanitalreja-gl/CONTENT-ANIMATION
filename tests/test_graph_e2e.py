"""Whole pipeline with fake providers: research (one provider failing), both gates, rebuild."""

import json
import re
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from pipeline.core import llm
from pipeline.core.checkpoint import state_serializer
from pipeline.core.llm.types import LLMResult
from pipeline.core.state import CheckResult, PipelineState
from pipeline.graph import build_graph
from pipeline.core.state import (
    SceneAudio, ScenePlan, SceneScript, SegmentPlan, SegmentPlanItem, SegmentScript, WordTiming,
)


def fake_plan() -> SegmentPlan:
    kinds = ["cover", "agenda", "definition", "summary"]
    return SegmentPlan(summary="Two segments.", segments=[
        SegmentPlanItem(number=n, title=f"Segment {n}", goal="g", topics=["t"], outcomes=["o"],
                        scenes=[ScenePlan(kind=k, idea=f"{k} idea") for k in kinds], est_minutes=3.0)
        for n in (1, 2)])


@pytest.fixture
def fakes(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # output_root "." -> everything lands in tmp_path
    seen = {"plan_prompts": [], "script_prompts": []}

    def ok_research(prompt, settings, cfg):
        return LLMResult(text=f"# brief by {settings['model']}\nclaim [source: u, accessed 2026-12-18]",
                         model=settings["model"], searches=3, cost_usd=0.4)

    def failing_research(prompt, settings, cfg):
        raise ConnectionError("gemini down")

    monkeypatch.setitem(llm.RESEARCH_PROVIDERS, "openai", ok_research)
    monkeypatch.setitem(llm.RESEARCH_PROVIDERS, "claude", ok_research)
    monkeypatch.setitem(llm.RESEARCH_PROVIDERS, "gemini", failing_research)
    monkeypatch.setattr("pipeline.phase1_knowledge.step2_research.research.retry_settings",
                        lambda cfg: {"attempts": 5, "base_delay": 0, "max_delay": 0})
    monkeypatch.setattr(llm, "generate", lambda prompt, model, cfg, **kw: LLMResult(
        text="# KNOWLEDGE\nreconciled from: " + ", ".join(re.findall(r"=== BRIEF: (\w+)", prompt)), model=model))

    def structured(prompt, model, schema, cfg, **kw):
        if schema is SegmentPlan:
            seen["plan_prompts"].append(prompt)
            return fake_plan(), LLMResult(text="", model=model)
        number = int(re.search(r"Segment number: (\d+)", prompt).group(1))
        seen["script_prompts"].append((number, prompt))
        kinds = ["cover", "agenda", "definition", "summary"]
        scenes = [SceneScript(kind=k, title=k, narration=f"Segment {number} {k} narration.",
                              stage_html=f"<div data-el='box'>{k}</div>") for k in kinds]
        return SegmentScript(title=f"Segment {number}", tagline="tag", scenes=scenes), LLMResult(text="", model=model)

    monkeypatch.setattr(llm, "generate_structured", structured)

    def fake_voice(index, text, out_dir, voice_cfg):
        path = Path(out_dir) / f"scene-{index:02d}.mp3"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fake-mp3")
        words = [WordTiming(text=w, start=i * 0.4, end=(i + 1) * 0.4) for i, w in enumerate(text.split())]
        return SceneAudio(index=index, path=str(path), duration=words[-1].end, words=words)

    monkeypatch.setattr("pipeline.phase2_content.step2_build.build.voice_scene", fake_voice)
    monkeypatch.setattr("pipeline.phase2_content.utils.check_visual_overlap",
                        lambda seg, script, rules: CheckResult(segment=seg, check="visual_overlap", status="ok"))
    return seen


def run_until_interrupt(graph, payload, config):
    result = graph.invoke(payload, config)
    interrupts = result.get("__interrupt__")
    return result, (interrupts[0].value if interrupts else None)


def test_full_run_with_both_gates(fakes, excel_file, tmp_path):
    graph = build_graph(MemorySaver(serde=state_serializer()))
    config = {"configurable": {"thread_id": "t1"}}
    state = PipelineState(excel_path=str(excel_file), week=3, run_id="run1")

    # Phase 1 -> Gate 1
    result, gate = run_until_interrupt(graph, state, config)
    assert gate["gate"] == "gate1" and len(gate["segments"]) == 2
    assert {b["provider"]: b["status"] for b in gate["briefs"]} == {
        "openai": "ok", "claude": "ok", "gemini": "failed"}
    out = tmp_path / "great-learning-program" / "week-3-agents-and-tools"
    assert (out / "research" / "research-prompt.md").exists()
    assert (out / "research" / "research-brief-openai.md").exists()
    assert not (out / "research" / "research-brief-gemini.md").exists()
    assert "openai, claude" in (out / "knowledge" / "knowledge.md").read_text() or \
           "claude, openai" in (out / "knowledge" / "knowledge.md").read_text()

    # Gate 1 rejected -> plan is regenerated and the notes reach the prompt
    result, gate = run_until_interrupt(graph, Command(resume={"approved": False, "notes": "merge the last two topics"}), config)
    assert gate["gate"] == "gate1"
    assert "merge the last two topics" in fakes["plan_prompts"][-1]
    assert "merge the last two topics" not in fakes["plan_prompts"][0]

    # Gate 1 approved -> both segments built and checked -> Gate 2
    result, gate = run_until_interrupt(graph, Command(resume={"approved": True}), config)
    assert gate["gate"] == "gate2"
    assert [s["number"] for s in gate["segments"]] == [1, 2]
    for n in (1, 2):
        seg = out / "segments" / f"segment-{n:02d}"
        for name in ("video.html", "script.md", "captions.srt", "build.json", "timing.json"):
            assert (seg / name).exists(), f"{name} missing for segment {n}"
    html = (out / "segments" / "segment-01" / "video.html").read_text(encoding="utf-8")
    assert "{{" not in html and "data:audio/mpeg;base64," in html
    assert (out / "review" / "review-sheet.md").exists()

    # Gate 2 asks for a rebuild of segment 2 only
    before = {n: (out / "segments" / f"segment-{n:02d}" / "video.html").stat().st_mtime_ns for n in (1, 2)}
    scripts_before = len(fakes["script_prompts"])
    result, gate = run_until_interrupt(
        graph, Command(resume={"approved": False, "segment_notes": {"2": "shorter agenda"}}), config)
    assert gate["gate"] == "gate2"
    rebuilt = fakes["script_prompts"][scripts_before:]
    assert [n for n, _ in rebuilt] == [2] and "shorter agenda" in rebuilt[0][1]
    assert (out / "segments" / "segment-01" / "video.html").stat().st_mtime_ns == before[1]

    # Gate 2 approved -> finished
    result, gate = run_until_interrupt(graph, Command(resume={"approved": True}), config)
    assert gate is None
    final = PipelineState.model_validate(result)
    assert final.gate2.approved and len(final.builds) == 2

    # Log: JSON lines, timestamps on every line, the gemini failure and its 5 attempts recorded
    rows = [json.loads(line) for line in (out / "logs" / "run1.jsonl").read_text().splitlines()]
    assert all("ts" in r for r in rows)
    attempts = [r for r in rows if r["node"] == "research.gemini" and r["event"] == "attempt"]
    assert len(attempts) == 5 and all(r["status"] == "failed" for r in attempts)
    assert any(r["node"] == "research.gemini" and r["event"] == "brief" and r["status"] == "failed" for r in rows)
    assert any(r["node"] == "gate1" and r["event"] == "decision" for r in rows)


def test_run_stops_when_every_provider_fails(fakes, excel_file, monkeypatch):
    def down(prompt, settings, cfg):
        raise ConnectionError("down")

    for name in ("openai", "claude", "gemini"):
        monkeypatch.setitem(llm.RESEARCH_PROVIDERS, name, down)
    graph = build_graph(MemorySaver(serde=state_serializer()))
    with pytest.raises(RuntimeError, match="Every research provider failed"):
        graph.invoke(PipelineState(excel_path=str(excel_file), week=3, run_id="run2"),
                     {"configurable": {"thread_id": "t2"}})


def test_failed_run_resumes_from_last_good_node_with_sqlite(fakes, excel_file, tmp_path, monkeypatch):
    from pipeline.core.checkpoint import open_checkpointer

    research_calls = {"n": 0}
    real = llm.RESEARCH_PROVIDERS["openai"]

    def counting(prompt, settings, cfg):
        research_calls["n"] += 1
        return real(prompt, settings, cfg)

    monkeypatch.setitem(llm.RESEARCH_PROVIDERS, "openai", counting)
    good_generate = llm.generate
    state = {"fail": True}

    def flaky_generate(prompt, model, cfg, **kw):
        if state["fail"]:
            raise TimeoutError("reconcile model timed out")
        return good_generate(prompt, model, cfg, **kw)

    monkeypatch.setattr(llm, "generate", flaky_generate)
    monkeypatch.setattr("pipeline.phase1_knowledge.step3_reconcile.reconcile.retry_settings",
                        lambda cfg: {"attempts": 2, "base_delay": 0, "max_delay": 0})
    config = {"configurable": {"thread_id": "resume-me"}}
    db = tmp_path / "ck.sqlite"

    with open_checkpointer(db) as saver:
        graph = build_graph(saver)
        with pytest.raises(TimeoutError):
            graph.invoke(PipelineState(excel_path=str(excel_file), week=3, run_id="run3"), config)
    assert research_calls["n"] == 1

    state["fail"] = False
    with open_checkpointer(db) as saver:  # a new process would do exactly this
        graph = build_graph(saver)
        result, gate = run_until_interrupt(graph, None, config)
    assert gate["gate"] == "gate1"
    assert research_calls["n"] == 1, "research must not run again on resume"

    log = tmp_path / "great-learning-program" / "week-3-agents-and-tools" / "logs" / "run3.jsonl"
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert any(r["node"] == "reconcile" and r["status"] == "failed" and "TimeoutError" in r["error"] for r in rows)
