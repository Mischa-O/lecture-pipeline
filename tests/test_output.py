import json
import re
from pathlib import Path

import pytest

import video_to_transcript

from video_to_transcript.output import (
    PARAGRAPH_GAP_SECONDS,
    build_json,
    output_paths,
    render_markdown,
    write_transcript,
)
from video_to_transcript.transcript import Segment, Transcript


def seg(start: float, end: float, text: str) -> Segment:
    return Segment(start=start, end=end, text=text)


def test_render_markdown_joins_close_segments_into_one_paragraph():
    segments = (seg(0.0, 1.0, "Hello there."), seg(1.5, 2.5, "How are you?"))
    assert render_markdown(segments) == "Hello there. How are you?\n"


def test_render_markdown_splits_on_long_gap():
    segments = (seg(0.0, 1.0, "First topic."), seg(5.0, 6.0, "Second topic."))
    assert render_markdown(segments) == "First topic.\n\nSecond topic.\n"


def test_render_markdown_gap_boundary_is_exclusive():
    exactly = (seg(0.0, 1.0, "a"), seg(1.0 + PARAGRAPH_GAP_SECONDS, 4.0, "b"))
    assert render_markdown(exactly) == "a b\n"
    over = (seg(0.0, 1.0, "a"), seg(1.0 + PARAGRAPH_GAP_SECONDS + 0.01, 4.0, "b"))
    assert render_markdown(over) == "a\n\nb\n"


def test_render_markdown_threshold_is_two_seconds():
    # Pins the literal 2.0 (SPEC's "more than two seconds"): a 2.0s gap joins, just over splits.
    assert render_markdown((seg(0.0, 1.0, "a"), seg(3.0, 4.0, "b"))) == "a b\n"  # gap 2.00 joins
    assert render_markdown((seg(0.0, 1.0, "a"), seg(3.01, 4.0, "b"))) == "a\n\nb\n"  # gap 2.01 splits


def test_render_markdown_gap_is_measured_from_the_previous_segment():
    middle_split = (seg(0.0, 1.0, "a"), seg(1.2, 2.0, "b"), seg(5.0, 6.0, "c"))
    assert render_markdown(middle_split) == "a b\n\nc\n"
    # Each gap to the previous segment is under 2s, though the gap to the first exceeds it:
    # one paragraph, so the rule compares against the previous end, not the first.
    cumulative = (seg(0.0, 1.0, "a"), seg(2.5, 3.0, "b"), seg(4.5, 5.0, "c"))
    assert render_markdown(cumulative) == "a b c\n"


def test_render_markdown_empty_is_empty():
    assert render_markdown(()) == ""


def test_build_json_rounds_duration_but_passes_segment_times_through():
    transcript = Transcript(
        language="en", model="small", duration_seconds=372.456, segments=(seg(0.0, 4.839, "Hi."),)
    )
    data = build_json(
        transcript, source="clip.mp4", generated_at="2026-10-10T00:00:00Z", tool_version="1.2.3"
    )
    assert data["duration_seconds"] == 372.5
    assert data["segments"] == [{"start": 0.0, "end": 4.839, "text": "Hi."}]
    assert data["source"] == "clip.mp4"
    assert data["language"] == "en"
    assert data["model"] == "small"
    assert data["generated_at"] == "2026-10-10T00:00:00Z"
    assert data["tool_version"] == "1.2.3"


def test_write_transcript_writes_utf8_indented_json_and_text_md(tmp_path):
    media = tmp_path / "rede.mp4"
    media.write_bytes(b"")
    transcript = Transcript(
        language="de",
        model="small",
        duration_seconds=12.34,
        segments=(seg(0.0, 1.0, "Grüße aus München"),),
    )
    write_transcript(transcript, media)

    text_json = (tmp_path / "rede.json").read_text(encoding="utf-8")
    assert "Grüße aus München" in text_json  # non-ASCII kept, not \u-escaped
    assert "\\u00fc" not in text_json
    assert text_json.endswith("\n")
    assert '\n  "source"' in text_json  # two-space indent

    data = json.loads(text_json)
    assert list(data) == [
        "source", "language", "model", "duration_seconds", "generated_at", "tool_version", "segments",
    ]
    assert data["source"] == "rede.mp4"
    assert data["language"] == "de"
    assert data["model"] == "small"
    assert data["duration_seconds"] == 12.3
    assert data["segments"] == [{"start": 0.0, "end": 1.0, "text": "Grüße aus München"}]
    assert data["tool_version"] == video_to_transcript.__version__
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", data["generated_at"])
    assert (tmp_path / "rede.md").read_text(encoding="utf-8") == "Grüße aus München\n"


def test_output_paths_derives_siblings_and_rejects_an_empty_name():
    assert output_paths(Path("/a/clip.mp4")) == (Path("/a/clip.json"), Path("/a/clip.md"))
    with pytest.raises(ValueError, match="output name"):
        output_paths(Path("."))


def _transcript() -> Transcript:
    return Transcript(
        language="en", model="small", duration_seconds=1.0, segments=(seg(0.0, 1.0, "hi"),)
    )


def test_write_transcript_refuses_a_symlinked_output_and_leaves_no_partial_pair(tmp_path):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"")
    target = tmp_path / "outside.md"
    (tmp_path / "clip.md").symlink_to(target)  # a planted symlink for the MD output

    with pytest.raises(ValueError, match="symlink"):
        write_transcript(_transcript(), media)

    assert not target.exists()  # the symlink target was not written through
    assert not (tmp_path / "clip.json").exists()  # and no fresh JSON was left beside it
