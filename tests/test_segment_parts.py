from pipeline.core.state import ResearchBrief, SceneAudio, SceneScript, SegmentScript, WordTiming
from pipeline.phase1_knowledge.utils import diff_knowledge, find_stale_segments
from pipeline.phase2_content.utils import (
    build_subtitles, check_narration, check_scene_order, check_subtitle_length, find_overlaps,
    restore_punctuation, scene_starts, spread_sentence, to_srt,
)


def audio(index, text, per_word=0.4):
    words = [WordTiming(text=w, start=i * per_word, end=(i + 1) * per_word) for i, w in enumerate(text.split())]
    return SceneAudio(index=index, path="x.mp3", duration=words[-1].end, words=words)


def script(*kinds, narration="Hello there."):
    return SegmentScript(title="T", tagline="t", scenes=[
        SceneScript(kind=k, title=k, narration=narration if i == 0 else f"Scene {i} says words.", stage_html="")
        for i, k in enumerate(kinds)])


def test_scene_starts_include_lead_in_and_hold():
    a = [audio(1, "one two"), audio(2, "three")]
    assert scene_starts(a) == [0.0, 0.5 + 0.8 + 1.0]


def test_subtitles_respect_max_chars_and_srt_format():
    text = "This is a fairly long sentence that must be broken into several subtitle lines to fit."
    lines = build_subtitles([audio(1, text)], max_chars=30)
    assert len(lines) > 1 and all(len(ln.text) <= 30 for ln in lines)
    assert lines == sorted(lines, key=lambda ln: ln.start)
    srt = to_srt(lines)
    assert srt.startswith("1\n00:00:00,") and " --> " in srt


def test_scene_order_check():
    assert check_scene_order(1, script("cover", "agenda", "definition", "summary"), {"first": ["cover", "agenda"], "last": "summary"}).status == "ok"
    bad = check_scene_order(1, script("agenda", "cover", "definition"), {"first": ["cover", "agenda"], "last": "summary"})
    assert bad.status == "failed" and len(bad.messages) == 3


def test_narration_check_flags_dash_and_repeated_openers():
    rules = {"banned_patterns": ["\u2014"]}
    s = script("cover", "agenda", narration="Today we learn \u2014 a lot.")
    s.scenes[1].narration = "Today we learn more."
    result = check_narration(1, s, rules)
    assert result.status == "failed"
    assert any("banned pattern" in m for m in result.messages)
    assert any("open with" in m for m in result.messages)


def test_subtitle_length_check():
    lines = build_subtitles([audio(1, "word " * 30)], max_chars=200)
    assert check_subtitle_length(1, lines, 70).status == "failed"
    assert check_subtitle_length(1, build_subtitles([audio(1, "word " * 30)], 60), 70).status == "ok"


def test_overlap_and_out_of_bounds():
    canvas = {"width": 1920, "height": 1080}
    rects = [
        {"name": "a", "x": 0, "y": 0, "w": 100, "h": 100},
        {"name": "b", "x": 50, "y": 50, "w": 100, "h": 100},      # overlaps a
        {"name": "c", "x": 1900, "y": 0, "w": 100, "h": 50},      # outside canvas
        {"name": "d", "x": 100, "y": 0, "w": 50, "h": 50},        # touches a only at the edge
    ]
    msgs = find_overlaps(rects, canvas, 4)
    assert any("'a' overlaps 'b'" in m for m in msgs)
    assert any("'c' is outside" in m for m in msgs)
    assert not any("'d'" in m and "overlaps" in m and "'a'" in m for m in msgs)


def test_diff_knowledge():
    assert diff_knowledge("a\nb", "a\nb") == (False, "")
    changed, diff = diff_knowledge("a\nb", "a\nc")
    assert changed and "-b" in diff and "+c" in diff
    assert diff_knowledge(None, "x")[0] is True


def test_find_stale_segments(tmp_path):
    for n, sha in [(1, "old"), (2, "new")]:
        d = tmp_path / "segments" / f"segment-{n:02d}"
        d.mkdir(parents=True)
        (d / "build.json").write_text(f'{{"number": {n}, "knowledge_sha256": "{sha}"}}')
    assert find_stale_segments(tmp_path, "new") == [1]


def test_brief_model():
    assert ResearchBrief(provider="x", model="m", status="failed", error="e").path is None


def test_restore_punctuation_keeps_full_stops_and_handles_mismatch():
    narration = "Welcome to the test. It works, really."
    spoken = ["Welcome", "to", "the", "test", "It", "works", "really"]
    words = [WordTiming(text=t, start=i, end=i + 1) for i, t in enumerate(spoken)]
    assert [w.text for w in restore_punctuation(words, narration)] == \
        ["Welcome", "to", "the", "test.", "It", "works,", "really."]
    # a spoken token that is not in the narration keeps Edge's text and does not derail the rest
    odd = [WordTiming(text="Welcome", start=0, end=1), WordTiming(text="zzz", start=1, end=2),
           WordTiming(text="the", start=2, end=3), WordTiming(text="test", start=3, end=4)]
    assert [w.text for w in restore_punctuation(odd, narration)] == ["Welcome", "zzz", "the", "test."]


def test_spread_sentence_covers_the_sentence_in_order():
    words = spread_sentence("Agents call tools.", 1.0, 3.0)
    assert [w.text for w in words] == ["Agents", "call", "tools."]
    assert words[0].start == 1.0 and abs(words[-1].end - 3.0) < 1e-9
    assert all(a.end <= b.start + 1e-9 for a, b in zip(words, words[1:]))
