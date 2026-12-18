"""Phase 2 helpers: plan/script rendering, voice, subtitles, HTML assembly, checks, review sheet, gate summaries."""

import asyncio
import base64
import json
import re
from html import escape
from pathlib import Path

import edge_tts
from mutagen.mp3 import MP3

from pipeline.core.config import REPO_ROOT
from pipeline.core.files import fill_template, read_text
from pipeline.core.state import (
    CheckResult, PipelineState, SceneAudio, SegmentPlan, SegmentPlanItem, SegmentScript,
    SubtitleLine, WordTiming,
)


# ---------- plan and script rendering ----------


def render_plan_markdown(plan: SegmentPlan, week_label: str) -> str:
    lines = [f"# Segment plan: {week_label}", "", plan.summary, ""]
    total = sum(s.est_minutes for s in plan.segments)
    lines += [f"Segments: {len(plan.segments)} | Estimated runtime: {total:.1f} min", ""]
    for s in plan.segments:
        lines += [f"## Segment {s.number}: {s.title}", "", f"Goal: {s.goal}", "",
                  f"Topics: {', '.join(s.topics)}", f"Outcomes: {', '.join(s.outcomes)}",
                  f"Estimated: {s.est_minutes:.1f} min", "", "| # | Kind | Idea |", "|---|---|---|"]
        lines += [f"| {n} | {sc.kind} | {sc.idea} |" for n, sc in enumerate(s.scenes, 1)]
        lines.append("")
    return "\n".join(lines)


def render_segment_plan(item: SegmentPlanItem) -> str:
    scenes = "\n".join(f"{n}. [{s.kind}] {s.idea}" for n, s in enumerate(item.scenes, 1))
    return (f"Title: {item.title}\nGoal: {item.goal}\nTopics: {', '.join(item.topics)}\n"
            f"Outcomes: {', '.join(item.outcomes)}\nScenes:\n{scenes}")


def script_markdown(script: SegmentScript) -> str:
    lines = [f"# {script.title}", "", f"_{script.tagline}_", ""]
    for n, scene in enumerate(script.scenes, 1):
        lines += [f"## Scene {n}: {scene.title} ({scene.kind})", "", scene.narration, ""]
    return "\n".join(lines)


# ---------- voice (Edge TTS) ----------


TICKS_PER_SECOND = 10_000_000  # Edge reports offsets in 100 ns ticks


def _norm(token: str) -> str:
    return re.sub(r"[\W_]+", "", token).lower()


def restore_punctuation(words: list[WordTiming], narration: str) -> list[WordTiming]:
    """Edge's word timings drop punctuation. Put it back from the narration, so subtitles
    keep their full stops and commas. Words that cannot be matched keep Edge's text."""
    tokens = narration.split()
    pos = 0
    out = []
    for w in words:
        text = w.text
        for j in range(pos, min(pos + 4, len(tokens))):  # look a few tokens ahead, never far
            if _norm(tokens[j]) == _norm(w.text) and _norm(w.text):
                text, pos = tokens[j], j + 1
                break
        out.append(WordTiming(text=text, start=w.start, end=w.end))
    return out


def spread_sentence(text: str, start: float, end: float) -> list[WordTiming]:
    """Estimate word times inside one sentence, in proportion to word length."""
    tokens = text.split()
    total = sum(len(t) for t in tokens) or 1
    out, t = [], start
    for token in tokens:
        step = (end - start) * len(token) / total
        out.append(WordTiming(text=token, start=t, end=t + step))
        t += step
    return out


async def _stream(text: str, voice: str, rate: str, boundary: str) -> tuple[bytes, list[WordTiming]]:
    communicate = edge_tts.Communicate(text, voice, rate=rate, boundary=boundary)
    audio = bytearray()
    words: list[WordTiming] = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
        elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
            start = chunk["offset"] / TICKS_PER_SECOND
            end = start + chunk["duration"] / TICKS_PER_SECOND
            if chunk["type"] == "WordBoundary":
                words.append(WordTiming(text=chunk["text"], start=start, end=end))
            else:
                words.extend(spread_sentence(chunk["text"], start, end))
    if not audio:
        raise RuntimeError("Edge TTS returned no audio")
    return bytes(audio), words


async def _synthesize(text: str, voice: str, rate: str, out_path: Path) -> list[WordTiming]:
    """Word timings first. Some voices (the multilingual ones) reject word timings for certain
    sentences every time; then fall back to sentence timings with words spread inside each sentence."""
    try:
        audio, words = await _stream(text, voice, rate, "WordBoundary")
    except edge_tts.exceptions.NoAudioReceived:
        audio, words = await _stream(text, voice, rate, "SentenceBoundary")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(audio)
    return words


def voice_scene(index: int, text: str, out_dir: Path, voice_cfg: dict) -> SceneAudio:
    """Voice one scene. Never use a negative rate: it stretches the audio."""
    rate = voice_cfg.get("rate", "+0%")
    if rate.startswith("-"):
        raise ValueError(f"Negative voice rate {rate!r} is not allowed")
    path = out_dir / f"scene-{index:02d}.mp3"
    words = restore_punctuation(asyncio.run(_synthesize(text, voice_cfg["voice"], rate, path)), text)
    duration = MP3(str(path)).info.length
    return SceneAudio(index=index, path=str(path), duration=duration, words=words)


# ---------- subtitles and SRT ----------


LEAD_IN = 0.5   # silence before the first word of every scene


HOLD = 1.0      # finished picture holds after the last word


def scene_starts(audios: list[SceneAudio]) -> list[float]:
    """Start time of each scene, with lead-in and hold included."""
    starts, t = [], 0.0
    for a in audios:
        starts.append(t)
        t += LEAD_IN + a.duration + HOLD
    return starts


def split_lines(audio: SceneAudio, scene_start: float, max_chars: int) -> list[SubtitleLine]:
    """Group words into lines of at most max_chars, breaking after sentence ends when possible."""
    lines: list[list] = [[]]
    for word in audio.words:
        current = " ".join(w.text for w in lines[-1])
        if lines[-1] and len(current) + 1 + len(word.text) > max_chars:
            lines.append([])
        lines[-1].append(word)
        if word.text.endswith((".", "?", "!")):
            lines.append([])
    lines = [ln for ln in lines if ln]
    out = []
    for n, words in enumerate(lines):
        start = scene_start + LEAD_IN + words[0].start
        nxt = lines[n + 1][0].start if n + 1 < len(lines) else words[-1].end
        out.append(SubtitleLine(scene=audio.index, text=" ".join(w.text for w in words),
                                start=start, end=scene_start + LEAD_IN + max(nxt, words[-1].end)))
    return out


def build_subtitles(audios: list[SceneAudio], max_chars: int) -> list[SubtitleLine]:
    lines: list[SubtitleLine] = []
    for audio, start in zip(audios, scene_starts(audios)):
        lines.extend(split_lines(audio, start, max_chars))
    return lines


def _stamp(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(lines: list[SubtitleLine]) -> str:
    blocks = [f"{n}\n{_stamp(ln.start)} --> {_stamp(ln.end)}\n{ln.text}\n" for n, ln in enumerate(lines, 1)]
    return "\n".join(blocks)


# ---------- HTML assembly ----------


TEMPLATE_PATH = REPO_ROOT / "templates" / "html" / "segment.html"


def _data_uri(path: str) -> str:
    return "data:audio/mpeg;base64," + base64.b64encode(Path(path).read_bytes()).decode("ascii")


def build_html(script: SegmentScript, audios: list[SceneAudio], subtitles: list[SubtitleLine],
               template_path: Path = TEMPLATE_PATH) -> str:
    starts = scene_starts(audios)
    scenes = [
        {"kind": sc.kind, "title": sc.title, "html": sc.stage_html, "audio": _data_uri(a.path),
         "start": start, "duration": LEAD_IN + a.duration + HOLD}
        for sc, a, start in zip(script.scenes, audios, starts)
    ]
    total = starts[-1] + LEAD_IN + audios[-1].duration + HOLD
    payload = {"scenes": scenes, "subtitles": [s.model_dump() for s in subtitles], "total": total}
    # "</" inside JSON in a <script> block would end the script early
    segment_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return fill_template(read_text(template_path), {
        "TITLE": escape(script.title), "TAGLINE": escape(script.tagline), "SEGMENT_JSON": segment_json,
    })


# ---------- automated checks ----------


def check_scene_order(segment: int, script: SegmentScript, rules: dict) -> CheckResult:
    kinds = [s.kind.lower() for s in script.scenes]
    msgs = []
    for pos, want in enumerate(rules.get("first", [])):
        if len(kinds) <= pos or kinds[pos] != want:
            msgs.append(f"scene {pos + 1} should be '{want}', found '{kinds[pos] if len(kinds) > pos else 'nothing'}'")
    last = rules.get("last")
    if last and (not kinds or kinds[-1] != last):
        msgs.append(f"last scene should be '{last}', found '{kinds[-1] if kinds else 'nothing'}'")
    return CheckResult(segment=segment, check="scene_order", status="failed" if msgs else "ok", messages=msgs)


def check_narration(segment: int, script: SegmentScript, rules: dict) -> CheckResult:
    msgs = []
    patterns = [re.compile(p, re.IGNORECASE) for p in rules.get("banned_patterns", [])]
    openers: dict[str, int] = {}
    for n, scene in enumerate(script.scenes, 1):
        for pat in patterns:
            for match in pat.finditer(scene.narration):
                msgs.append(f"scene {n}: banned pattern {pat.pattern!r} at '{match.group(0)}'")
        if not scene.narration.strip():
            msgs.append(f"scene {n}: narration is empty")
        first = " ".join(scene.narration.split()[:2]).lower()
        if first:
            openers[first] = openers.get(first, 0) + 1
    msgs += [f"{count} scenes open with '{op}'" for op, count in openers.items() if count > 1]
    return CheckResult(segment=segment, check="narration", status="failed" if msgs else "ok", messages=msgs)


def check_subtitle_length(segment: int, subtitles: list[SubtitleLine], max_chars: int) -> CheckResult:
    msgs = [f"line {n} is {len(s.text)} chars (max {max_chars}): '{s.text[:40]}...'"
            for n, s in enumerate(subtitles, 1) if len(s.text) > max_chars]
    return CheckResult(segment=segment, check="subtitle_length", status="failed" if msgs else "ok", messages=msgs)


def rects_overlap(a: dict, b: dict, min_px: float) -> bool:
    w = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    h = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
    return w > min_px and h > min_px


def find_overlaps(rects: list[dict], canvas: dict, min_px: float) -> list[str]:
    """rects: [{name, x, y, w, h}] in stage coordinates."""
    msgs = []
    for r in rects:
        if r["x"] < 0 or r["y"] < 0 or r["x"] + r["w"] > canvas["width"] or r["y"] + r["h"] > canvas["height"]:
            msgs.append(f"'{r['name']}' is outside the {canvas['width']}x{canvas['height']} canvas")
    for i, a in enumerate(rects):
        for b in rects[i + 1:]:
            if rects_overlap(a, b, min_px):
                msgs.append(f"'{a['name']}' overlaps '{b['name']}'")
    return msgs


def check_visual_overlap(segment: int, script: SegmentScript, rules: dict) -> CheckResult:
    """Render each scene's stage HTML in Chromium and compare the boxes of [data-el] elements."""
    if not rules.get("enabled", True):
        return CheckResult(segment=segment, check="visual_overlap", status="skipped", messages=["disabled in config"])
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return CheckResult(segment=segment, check="visual_overlap", status="skipped",
                           messages=["playwright is not installed"])
    canvas, min_px = rules["canvas"], rules.get("min_overlap_px", 4)
    msgs: list[str] = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": canvas["width"], "height": canvas["height"]})
            for n, scene in enumerate(script.scenes, 1):
                page.set_content(
                    f"<body style='margin:0'><div id='stage' style='position:relative;"
                    f"width:{canvas['width']}px;height:{canvas['height']}px'>{scene.stage_html}</div></body>")
                rects = page.evaluate(
                    """() => [...document.querySelectorAll('#stage [data-el]')].map(e => {
                        const r = e.getBoundingClientRect();
                        return {name: e.dataset.el, x: r.x, y: r.y, w: r.width, h: r.height};
                    })""")
                msgs += [f"scene {n}: {m}" for m in find_overlaps(rects, canvas, min_px)]
            browser.close()
    except Exception as exc:  # noqa: BLE001 - e.g. Chromium not installed: skip, don't fail the segment
        return CheckResult(segment=segment, check="visual_overlap", status="skipped",
                           messages=[f"could not render: {type(exc).__name__}: {exc} "
                                     "(run: python -m playwright install chromium)"])
    return CheckResult(segment=segment, check="visual_overlap", status="failed" if msgs else "ok", messages=msgs)


def run_all(segment: int, script: SegmentScript, subtitles: list[SubtitleLine], cfg: dict) -> list[CheckResult]:
    rules = cfg["checks"]
    return [
        check_scene_order(segment, script, rules["scene_order"]),
        check_narration(segment, script, rules["narration"]),
        check_subtitle_length(segment, subtitles, cfg["subtitles"]["max_chars_per_line"]),
        check_visual_overlap(segment, script, rules["visual_overlap"]),
    ]


# ---------- review sheet ----------


def review_sheet(state: PipelineState, results: list[CheckResult]) -> str:
    lines = [f"# Review sheet: {state.inputs.week_label}", "",
             "| Segment | Build | HTML | Checks |", "|---|---|---|---|"]
    for b in sorted(state.builds, key=lambda b: b.number):
        mine = [r for r in results if r.segment == b.number]
        summary = ", ".join(f"{r.check}: {r.status}" for r in mine) or "not run"
        lines.append(f"| {b.number} | {b.status} | {b.html_path or '-'} | {summary} |")
    lines.append("")
    for r in results:
        if r.status == "failed":
            lines += [f"## Segment {r.segment}: {r.check}", ""] + [f"- {m}" for m in r.messages] + [""]
    return "\n".join(lines)


# ---------- gate summaries ----------


def gate1_summary(state: PipelineState) -> dict:
    plan = state.segment_plan
    return {
        "gate": "gate1",
        "plan_path": str(Path(state.out_dir) / "plan" / "segment-plan.md"),
        "knowledge_path": state.knowledge.path,
        "segments": [{"number": s.number, "title": s.title, "scenes": len(s.scenes),
                      "est_minutes": s.est_minutes} for s in plan.segments],
        "est_minutes_total": round(sum(s.est_minutes for s in plan.segments), 1),
        "briefs": [{"provider": b.provider, "status": b.status} for b in state.briefs],
    }


def gate2_summary(state: PipelineState) -> dict:
    by_segment: dict[int, list] = {}
    for c in state.checks:
        by_segment.setdefault(c.segment, []).append({"check": c.check, "status": c.status,
                                                     "messages": c.messages[:5]})
    return {
        "gate": "gate2",
        "review_sheet": str(Path(state.out_dir) / "review" / "review-sheet.md"),
        "segments": [{"number": b.number, "status": b.status, "html": b.html_path,
                      "error": b.error, "checks": by_segment.get(b.number, [])}
                     for b in sorted(state.builds, key=lambda b: b.number)],
    }
