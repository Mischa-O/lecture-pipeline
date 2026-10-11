from pathlib import Path

import pytest

from video_to_transcript.output import (
    output_path,
    render_vtt,
    write_transcript,
)
from video_to_transcript.transcript import Segment, Transcript


def seg(start: float, end: float, text: str) -> Segment:
    return Segment(start=start, end=end, text=text)


def test_render_vtt_writes_one_cue_per_segment():
    segments = (seg(1.752, 6.892, "Well, this is going to be challenging."),
                seg(6.892, 11.372, "So we are at week three."))
    assert render_vtt(segments) == (
        "WEBVTT\n\n"
        "00:00:01.752 --> 00:00:06.892\nWell, this is going to be challenging.\n\n"
        "00:00:06.892 --> 00:00:11.372\nSo we are at week three.\n"
    )


def test_render_vtt_formats_hours_minutes_and_milliseconds():
    # 3723.004s is 1h 02m 03.004s; 3728.5s is 1h 02m 08.500s.
    segments = (seg(3723.004, 3728.5, "x"),)
    assert render_vtt(segments) == "WEBVTT\n\n01:02:03.004 --> 01:02:08.500\nx\n"


def test_render_vtt_rounds_sub_millisecond_times_to_three_places():
    # 4.8396s rounds to .840, not truncates to .839 — pins round-to-nearest, not truncation.
    assert render_vtt((seg(0.0, 4.8396, "hi"),)) == "WEBVTT\n\n00:00:00.000 --> 00:00:04.840\nhi\n"


def test_render_vtt_empty_is_the_header_alone():
    # No speech still yields a valid WebVTT file, not an empty one.
    assert render_vtt(()) == "WEBVTT\n"


def test_render_vtt_carries_rounded_milliseconds_into_the_next_second():
    # 0.9996s rounds to 1000 ms and must carry to 00:00:01.000, never 00:00:00.1000;
    # 59.9996s carries the minute to 00:01:00.000. Pins rounding total ms, not per field.
    assert render_vtt((seg(0.9996, 59.9996, "x"),)) == (
        "WEBVTT\n\n00:00:01.000 --> 00:01:00.000\nx\n"
    )


def test_render_vtt_collapses_interior_whitespace_so_a_cue_stays_one_line():
    # A blank line inside the text would otherwise end the cue early and let the next line
    # be misread as a cue; interior whitespace is collapsed to a single space.
    assert render_vtt((seg(0.0, 1.0, "first\n\nsecond"),)) == (
        "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nfirst second\n"
    )


def test_write_transcript_writes_a_utf8_vtt(tmp_path):
    media = tmp_path / "rede.mp4"
    media.write_bytes(b"")
    transcript = Transcript(
        language="de",
        model="small",
        duration_seconds=12.34,
        segments=(seg(0.0, 1.0, "Grüße aus München"),),
    )
    write_transcript(transcript, media)

    text = (tmp_path / "rede.vtt").read_text(encoding="utf-8")
    assert text == "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nGrüße aus München\n"
    assert not (tmp_path / "rede.json").exists()  # no JSON is written anymore
    assert not (tmp_path / "rede.md").exists()  # and no raw Markdown; the skill writes that


def test_output_path_derives_the_vtt_sibling_and_rejects_an_empty_name():
    assert output_path(Path("/a/clip.mp4")) == Path("/a/clip.vtt")
    with pytest.raises(ValueError, match="output name"):
        output_path(Path("."))


def _transcript() -> Transcript:
    return Transcript(
        language="en", model="small", duration_seconds=1.0, segments=(seg(0.0, 1.0, "hi"),)
    )


def test_write_transcript_refuses_a_symlinked_output_and_writes_nothing(tmp_path):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"")
    target = tmp_path / "outside.vtt"
    (tmp_path / "clip.vtt").symlink_to(target)  # a planted symlink for the VTT output

    with pytest.raises(ValueError, match="symlink"):
        write_transcript(_transcript(), media)

    assert not target.exists()  # the symlink target was not written through


def test_write_transcript_leaves_no_output_or_temp_when_the_write_fails(tmp_path, monkeypatch):
    # Atomic write: if the rename fails, no .vtt appears, so a later run retries rather than
    # skipping a truncated file, and the temp sibling is cleaned up.
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"")

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr("video_to_transcript.output.os.replace", boom)
    with pytest.raises(OSError):
        write_transcript(_transcript(), media)

    assert not (tmp_path / "clip.vtt").exists()
    assert list(tmp_path.glob(".*")) == []  # the dot-temp was removed, not left behind
