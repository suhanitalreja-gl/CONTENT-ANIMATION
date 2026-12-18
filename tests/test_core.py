import json

import pytest

from pipeline.core.cost import estimate_cost
from pipeline.core.files import fill_template, slugify, week_dir
from pipeline.core.logging import log_event, logged_node
from pipeline.core.retry import with_retry


def test_fill_template_fills_and_rejects_missing():
    assert fill_template("a {{X}} b {{ Y }}", {"X": "1", "Y": "2"}) == "a 1 b 2"
    with pytest.raises(KeyError):
        fill_template("{{MISSING}}", {})


def test_paths():
    assert slugify("Intro to Agents!") == "intro-to-agents"
    path = week_dir("out", "Great Learning", 3, "Agents and tools")
    assert path.as_posix() == "out/great-learning/week-3-agents-and-tools"


def test_cost_estimate():
    cfg = {"prices": {"m": {"input": 4.0, "output": 20.0, "per_1k_searches": 10.0}, "n": {"input": None}}}
    assert estimate_cost(cfg, "m", 1_000_000, 100_000, searches=20) == round(4 + 2 + 0.2, 4)
    assert estimate_cost(cfg, "n", 10, 10) is None
    assert estimate_cost(cfg, "unknown", 10, 10) is None


def test_retry_logs_each_failed_attempt_with_timestamp(tmp_path):
    log = tmp_path / "run.jsonl"
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise ConnectionError("boom")
        return "ok"

    assert with_retry(flaky, label="t", log_path=str(log), attempts=5, sleep=lambda s: None) == "ok"
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    failed = [r for r in rows if r["status"] == "failed"]
    assert len(failed) == 2 and all("ts" in r and "ConnectionError" in r["error"] for r in failed)


def test_retry_gives_up_after_five_attempts(tmp_path):
    calls = {"n": 0}

    def always():
        calls["n"] += 1
        raise ValueError("nope")

    with pytest.raises(ValueError):
        with_retry(always, label="t", log_path=str(tmp_path / "l.jsonl"), attempts=5, sleep=lambda s: None)
    assert calls["n"] == 5


def test_logged_node_records_failure_and_reraises(tmp_path):
    log = tmp_path / "run.jsonl"

    @logged_node("n")
    def node(state):
        raise RuntimeError("bad")

    with pytest.raises(RuntimeError):
        node({"log_path": str(log)})
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert rows[-1]["status"] == "failed" and rows[-1]["error"].startswith("RuntimeError")
    assert "ts" in rows[-1] and "traceback" in rows[-1]


def test_log_event_writes_one_json_line(tmp_path):
    log_event(tmp_path / "x" / "a.jsonl", "n", "e", "ok", k=1)
    row = json.loads((tmp_path / "x" / "a.jsonl").read_text())
    assert row["node"] == "n" and row["k"] == 1 and "ts" in row
