"""Reading WebVTT back into cues, headings, and a title, and the sibling-file names the
viewer builder relies on."""

import tempfile
from pathlib import Path

import pytest

from video_to_transcript.output import (
    annotated_pdf_path,
    clean_vtt_path,
    output_path,
    read_vtt,
    render_vtt,
    transcript_source,
    viewer_path,
    write_bytes_atomically,
    write_viewer,
)
from video_to_transcript.transcript import Segment, VttDocument


def test_read_vtt_round_trips_render_vtt():
    # What the tool writes, it can read back: same starts, ends, and text.
    segments = (Segment(1.752, 6.892, "Well, this is challenging."), Segment(6.892, 11.372, "Week three."))
    document = read_vtt_from(render_vtt(segments))
    assert document.cues == segments
    assert document.headings == ()
    assert document.title is None


def test_read_vtt_parses_title_and_section_headings():
    text = (
        "WEBVTT\n\n"
        "NOTE title: Lecture One\n\n"
        "NOTE heading: Introduction\n\n"
        "00:00:00.000 --> 00:00:02.000\nHello there.\n\n"
        "NOTE heading: The main idea\n\n"
        "00:00:10.000 --> 00:00:12.000\nNow the core.\n"
    )
    document = read_vtt_from(text)
    assert document.title == "Lecture One"
    assert [(h.start, h.text) for h in document.headings] == [(0.0, "Introduction"), (10.0, "The main idea")]
    assert [c.text for c in document.cues] == ["Hello there.", "Now the core."]


def test_read_vtt_parses_subheadings_as_level_3_headings():
    # `NOTE subheading:` is a level-3 heading, placed like `NOTE heading:` (level 2) on the
    # next cue; both land in `headings`, distinguished by level.
    text = (
        "WEBVTT\n\n"
        "NOTE heading: Section\n\n"
        "00:00:00.000 --> 00:00:01.000\ntop\n\n"
        "NOTE subheading: Sub-topic\n\n"
        "00:00:05.000 --> 00:00:06.000\nunder\n"
    )
    document = read_vtt_from(text)
    assert [(h.start, h.text, h.level) for h in document.headings] == [
        (0.0, "Section", 2),
        (5.0, "Sub-topic", 3),
    ]


def test_read_vtt_resets_heading_level_between_a_subheading_and_a_following_heading():
    # A level-3 sub-heading must not leak its level onto a later level-2 heading. The following
    # `NOTE heading:` is glued to its cue (no blank line) — the slip the skill is most likely to
    # make — so this also pins a glued heading reading at its own level.
    text = (
        "WEBVTT\n\n"
        "NOTE subheading: Sub first\n\n"
        "00:00:00.000 --> 00:00:01.000\na\n\n"
        "NOTE heading: Section after\n"
        "00:00:05.000 --> 00:00:06.000\nb\n"
    )
    document = read_vtt_from(text)
    assert [(h.start, h.text, h.level) for h in document.headings] == [
        (0.0, "Sub first", 3),
        (5.0, "Section after", 2),
    ]


def test_read_vtt_accepts_cue_identifiers_short_timestamps_and_settings():
    # A cue id line, the mm:ss.mmm short form, and cue settings after the end time are all
    # tolerated; the text is joined onto one line as render_vtt would have written it.
    text = (
        "WEBVTT\n\n"
        "intro-1\n01:02.500 --> 01:04.000 align:start position:10%\nLine one\nand two\n"
    )
    document = read_vtt_from(text)
    assert document.cues == (Segment(62.5, 64.0, "Line one and two"),)


def test_read_vtt_skips_a_malformed_cue_but_keeps_the_rest():
    text = (
        "WEBVTT\n\n"
        "oops --> nope\nbroken\n\n"
        "00:00:01.000 --> 00:00:02.000\ngood\n"
    )
    document = read_vtt_from(text)
    assert [c.text for c in document.cues] == ["good"]


def test_read_vtt_ignores_style_region_and_plain_notes():
    text = (
        "WEBVTT\n\n"
        "STYLE\n::cue { color: red }\n\n"
        "REGION\nid:r width:40%\n\n"
        "NOTE just a comment, not a heading\n\n"
        "00:00:00.000 --> 00:00:01.000\nkept\n"
    )
    document = read_vtt_from(text)
    assert [c.text for c in document.cues] == ["kept"]
    assert document.headings == ()
    assert document.title is None


def test_read_vtt_skips_a_cue_with_non_finite_timestamps():
    # `float("inf")`/`float("nan")` would parse, then serialize to JSON a browser cannot read
    # and blank the viewer. Such a cue is treated as malformed and skipped, like any other.
    text = (
        "WEBVTT\n\n"
        "00:00:inf --> 00:00:nan\nbad\n\n"
        "00:00:01.000 --> 00:00:02.000\ngood\n"
    )
    assert [c.text for c in read_vtt_from(text).cues] == ["good"]


def test_read_vtt_keeps_a_cue_when_a_note_shares_its_block():
    # A NOTE marker not blank-separated from the cue below it (an easy slip for the skill):
    # the block holds both, and the cue must survive with the heading attached to it, not be
    # swallowed into the comment.
    text = "WEBVTT\n\nNOTE title: T\n\nNOTE heading: Shared\n00:00:03.000 --> 00:00:04.000\nhello\n"
    document = read_vtt_from(text)
    assert [c.text for c in document.cues] == ["hello"]
    assert [(h.start, h.text) for h in document.headings] == [(3.0, "Shared")]
    assert document.title == "T"


def test_read_vtt_attaches_a_heading_to_the_next_valid_cue():
    # A heading whose immediate next block is malformed attaches to the following valid cue,
    # and a heading with no cue after it at all is dropped rather than left dangling.
    text = (
        "WEBVTT\n\n"
        "NOTE heading: Section A\n\n"
        "oops --> nope\nbroken\n\n"
        "00:00:05.000 --> 00:00:06.000\nreal\n\n"
        "NOTE heading: Trailing with no cue\n"
    )
    document = read_vtt_from(text)
    assert [(h.start, h.text) for h in document.headings] == [(5.0, "Section A")]


def test_read_vtt_marks_paragraph_starts_from_note_para():
    # A valueless `NOTE para` marks the next cue as a paragraph start; its time lands in
    # paragraph_starts, and the cues themselves are unaffected.
    text = (
        "WEBVTT\n\n"
        "00:00:00.000 --> 00:00:01.000\nfirst\n\n"
        "NOTE para\n\n"
        "00:00:05.000 --> 00:00:06.000\nsecond\n\n"
        "00:00:07.000 --> 00:00:08.000\nthird\n"
    )
    document = read_vtt_from(text)
    assert [c.text for c in document.cues] == ["first", "second", "third"]
    assert document.paragraph_starts == (5.0,)


def test_read_vtt_para_marker_can_share_a_cue_block_and_coexist_with_a_heading():
    # A `NOTE para` glued to the cue (no blank line), alongside a heading, marks and titles
    # the same cue — the paragraph start and the heading both attach to it.
    text = "WEBVTT\n\nNOTE heading: H\nNOTE para\n00:00:03.000 --> 00:00:04.000\nx\n"
    document = read_vtt_from(text)
    assert document.paragraph_starts == (3.0,)
    assert [(h.start, h.text) for h in document.headings] == [(3.0, "H")]


def test_read_vtt_empty_transcript_is_no_cues():
    assert read_vtt_from("WEBVTT\n").cues == ()
    assert read_vtt_from("WEBVTT\n").paragraph_starts == ()


def test_path_helpers_name_the_siblings():
    media = Path("/a/clip.mp4")
    assert output_path(media) == Path("/a/clip.vtt")
    assert clean_vtt_path(media) == Path("/a/clip.clean.vtt")
    assert viewer_path(media) == Path("/a/clip.html")
    assert annotated_pdf_path(Path("/a/clip.pdf")) == Path("/a/clip.annotated.pdf")


def test_path_helpers_reject_a_nameless_path():
    with pytest.raises(ValueError, match="output name"):
        clean_vtt_path(Path("."))


def test_transcript_source_prefers_clean_then_raw_then_none(tmp_path):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"")
    assert transcript_source(media) is None
    (tmp_path / "clip.vtt").write_text("WEBVTT\n", encoding="utf-8")
    assert transcript_source(media) == tmp_path / "clip.vtt"
    (tmp_path / "clip.clean.vtt").write_text("WEBVTT\n", encoding="utf-8")
    assert transcript_source(media) == tmp_path / "clip.clean.vtt"  # the corrected one wins


def test_write_viewer_writes_the_content_on_the_success_path(tmp_path):
    page = tmp_path / "clip.html"
    write_viewer("<html>ok</html>", page)
    assert page.read_text(encoding="utf-8") == "<html>ok</html>"
    assert list(tmp_path.glob(".*")) == []  # no dot-temp left behind


def test_write_viewer_refuses_a_symlink_and_writes_nothing_through_it(tmp_path):
    target = tmp_path / "clip.html"
    (tmp_path / "outside.html").write_text("original", encoding="utf-8")
    target.symlink_to(tmp_path / "outside.html")
    with pytest.raises(ValueError, match="symlink"):
        write_viewer("<html></html>", target)
    # The symlink target was not written through.
    assert (tmp_path / "outside.html").read_text(encoding="utf-8") == "original"


def test_write_viewer_leaves_existing_content_and_no_temp_when_the_write_fails(tmp_path, monkeypatch):
    page = tmp_path / "page.html"
    page.write_text("old", encoding="utf-8")  # a prior good viewer
    monkeypatch.setattr("video_to_transcript.output.os.replace", _boom)
    with pytest.raises(OSError):
        write_viewer("<html>new</html>", page)
    assert page.read_text(encoding="utf-8") == "old"  # the failed write did not clobber it
    assert list(tmp_path.glob(".*")) == []  # the dot-temp was cleaned up


def test_write_bytes_atomically_writes_then_refuses_a_symlink(tmp_path):
    # The binary counterpart of write_text_atomically, used for the annotated PDF: it writes
    # the bytes, leaves no temp, and refuses a symlinked destination (never writes through it).
    out = tmp_path / "clip.annotated.pdf"
    write_bytes_atomically(out, b"%PDF-1.7\n")
    assert out.read_bytes() == b"%PDF-1.7\n"
    assert list(tmp_path.glob(".*")) == []

    (tmp_path / "outside.pdf").write_bytes(b"original")
    link = tmp_path / "linked.annotated.pdf"
    link.symlink_to(tmp_path / "outside.pdf")
    with pytest.raises(ValueError, match="symlink"):
        write_bytes_atomically(link, b"new")
    assert (tmp_path / "outside.pdf").read_bytes() == b"original"


def test_read_vtt_refuses_a_symlinked_source(tmp_path):
    # The read side honors no-escape-the-named-directory just as the write side does.
    (tmp_path / "real.vtt").write_text("WEBVTT\n", encoding="utf-8")
    link = tmp_path / "clip.clean.vtt"
    link.symlink_to(tmp_path / "real.vtt")
    with pytest.raises(ValueError, match="symlink"):
        read_vtt(link)


def _boom(*args, **kwargs):
    raise OSError("disk full")


def read_vtt_from(text: str) -> VttDocument:
    """Parse `text` as a WebVTT file, using a temp dir that is cleaned up after the read."""
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "t.vtt"
        path.write_text(text, encoding="utf-8")
        return read_vtt(path)
