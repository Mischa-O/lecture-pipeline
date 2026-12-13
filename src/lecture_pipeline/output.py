"""The file side of the tool: the WebVTT format (read and write) and every output name
beside a media file. It knows nothing about faster-whisper.

The cue syntax (the `WEBVTT` header, the `-->` timing line, and the `HH:MM:SS.mmm`
timestamps) follows the W3C WebVTT specification: https://www.w3.org/TR/webvtt1/."""

from __future__ import annotations

import math
import os
from collections.abc import Callable
from pathlib import Path

from .transcript import Heading, Segment, Transcript, VttDocument


def output_path(media: Path) -> Path:
    """The `.vtt` path for a media file. Raises ValueError for a name with no stem to
    attach a suffix to (`.` or an empty string); a defensive guard, unreachable for a real
    media file."""
    try:
        return media.with_suffix(".vtt")
    except ValueError as error:
        raise ValueError(f"cannot form an output name from '{media.name}'") from error


def clean_vtt_path(media: Path) -> Path:
    """The `<stem>.clean.vtt` sibling — the cleanup skill's corrected transcript."""
    return _sibling(media, ".clean.vtt")


def viewer_path(media: Path) -> Path:
    """The `<stem>.html` sibling — the per-video viewer page."""
    return _sibling(media, ".html")


def annotated_pdf_path(slides_pdf: Path) -> Path:
    """The `<stem>.annotated.pdf` sibling of a slide deck — the deck with a notes page after
    each slide, written by the slide annotator. Takes the deck's path (`clip.pdf`), not the
    media file."""
    return _sibling(slides_pdf, ".annotated.pdf")


def transcript_source(media: Path) -> Path | None:
    """The transcript to build a viewer from: the corrected `<stem>.clean.vtt` when it
    exists, else the raw `<stem>.vtt`, else None when neither has been produced yet. The
    corrected one wins so the viewer shows the cleaned text and its headings when they
    exist, and falls back to the raw draft when cleanup has not run."""
    clean = clean_vtt_path(media)
    if clean.exists():
        return clean
    raw = output_path(media)
    return raw if raw.exists() else None


def _sibling(media: Path, suffix: str) -> Path:
    """`media` with its final suffix replaced by `suffix` (which includes its leading dot,
    and may itself contain a dot, as in `.clean.vtt`). Raises ValueError for a name with no
    stem, the same defensive guard as `output_path`."""
    if not media.stem or media.name in (".", ".."):
        raise ValueError(f"cannot form an output name from '{media.name}'")
    return media.with_name(media.stem + suffix)


def write_transcript(transcript: Transcript, media: Path) -> None:
    """Write `<stem>.vtt` next to the media file, atomically and refusing a symlinked path
    (see `write_text_atomically`), so a failed or interrupted write never leaves a truncated
    `.vtt` that a later run would skip as already transcribed."""
    write_text_atomically(output_path(media), render_vtt(transcript.segments))


def write_viewer(html: str, path: Path) -> None:
    """Write a viewer page to `path`, atomically and refusing a symlinked path. Atomic for
    the same reason as the transcript: the viewer builder skips a file whose `.html` already
    exists, so a truncated page left by a crash must never be mistaken for a finished one."""
    write_text_atomically(path, html)


def _refuse_symlink(path: Path) -> None:
    """Reject a symlinked path; a write never follows a planted link out of the directory."""
    if path.is_symlink():
        raise ValueError(f"refusing to write through the symlink {path}")


def write_text_atomically(path: Path, text: str) -> None:
    """Write `text` to `path` atomically; see `_atomic_write` for the guarantee."""
    _atomic_write(path, lambda tmp: tmp.write_text(text, encoding="utf-8"))


def write_bytes_atomically(path: Path, data: bytes) -> None:
    """Write `data` to `path` atomically — the binary counterpart used for the annotated
    PDF, so an interrupted write never leaves a truncated file; see `_atomic_write`."""
    _atomic_write(path, lambda tmp: tmp.write_bytes(data))


def _atomic_write(path: Path, write: Callable[[Path], object]) -> None:
    """Run `write` against a temp sibling, then `os.replace` it onto `path`, so the file
    either appears complete or not at all. Refuses a symlinked destination or temp first, so
    the write never follows a planted link out of the directory. The temp is a dotfile,
    which the directory walk skips, and is removed if the write fails."""
    _refuse_symlink(path)
    tmp = path.with_name(f".{path.name}.tmp")
    _refuse_symlink(tmp)
    try:
        write(tmp)
        os.replace(tmp, path)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise


def render_vtt(segments: tuple[Segment, ...]) -> str:
    """Render the segments as a WebVTT transcript: the `WEBVTT` header, then one cue per
    segment — a timestamp range and the segment's text on one line. The text is taken as
    already trimmed and non-empty, and any interior line break is collapsed to a space, so a
    cue is never split across lines or broken by a blank line. A transcript with no segments
    is the `WEBVTT` header alone, a valid empty cue list."""
    cues = [
        f"{_format_timestamp(s.start)} --> {_format_timestamp(s.end)}\n{_one_line(s.text)}"
        for s in segments
    ]
    return "\n\n".join(["WEBVTT", *cues]) + "\n"


def _one_line(text: str) -> str:
    """Collapse every run of whitespace, line breaks included, to a single space, so the
    text occupies one physical line in a cue."""
    return " ".join(text.split())


def _format_timestamp(seconds: float) -> str:
    """A WebVTT cue time, `HH:MM:SS.mmm`, from a count of seconds. Assumes a finite,
    non-negative input, as faster-whisper's segment times are."""
    milliseconds = round(seconds * 1000)
    hours, milliseconds = divmod(milliseconds, 3_600_000)
    minutes, milliseconds = divmod(milliseconds, 60_000)
    whole_seconds, milliseconds = divmod(milliseconds, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d}.{milliseconds:03d}"


def read_vtt(path: Path) -> VttDocument:
    """Parse a WebVTT file into the cues, section headings, and optional title the viewer
    needs. Reads this tool's own output and the subset of WebVTT a hand-made or cleaned file
    uses: a `WEBVTT` header, cues (an optional identifier line, a `-->` timing line, then
    text lines), and `NOTE` comments. Four `NOTE` forms the cleanup skill writes are read as
    structure: `NOTE title: <text>` sets the document title, `NOTE heading: <text>` and
    `NOTE subheading: <text>` title the section (level 2) or sub-section (level 3) starting at
    the next cue, and a valueless `NOTE para` marks the next cue as the start of a new
    paragraph in the full-text view. Every other block is ignored, as a
    player ignores it. A block with a `-->` line is a cue even when a `NOTE` marker shares it (a
    missing blank line), so a heading in the same block never absorbs the cue; a block whose
    timing line will not parse is skipped, so one malformed cue never loses the rest. Refuses
    a symlinked source, so reading never follows a planted link outside the named directory."""
    _refuse_symlink(path)
    cues: list[Segment] = []
    headings: list[Heading] = []
    paragraph_starts: list[float] = []
    title: str | None = None
    pending_heading: str | None = None
    pending_heading_level = 2
    pending_para = False

    def absorb_note(line: str) -> None:
        nonlocal title, pending_heading, pending_heading_level, pending_para
        label, _, value = line[len("NOTE"):].partition(":")
        key = label.strip().lower()
        if key == "title":
            title = value.strip() or title
        elif key in ("heading", "subheading"):
            pending_heading = value.strip() or None
            pending_heading_level = 2 if key == "heading" else 3
        elif key == "para":
            # A valueless marker (no colon): the next cue opens a paragraph.
            pending_para = True

    for block in _blocks(path.read_text(encoding="utf-8").lstrip("﻿")):
        timing = next((line for line in block if "-->" in line), None)
        if timing is None:
            # No cue in this block: a WEBVTT header, STYLE, REGION, or NOTE. Only a NOTE
            # (its keyword a whole token, not a prefix like NOTEBOOK) carries our markers.
            if _is_note(block[0]):
                absorb_note(" ".join(block))
            continue
        before = block[: block.index(timing)]
        for line in before:  # a NOTE marker sharing the cue's block (no blank line between)
            if _is_note(line):
                absorb_note(line)
        try:
            start, end = _parse_timing(timing)
        except ValueError:
            continue  # a malformed timing line: skip this cue, keep the rest
        text = " ".join(" ".join(block[block.index(timing) + 1:]).split())
        if not text:
            continue
        if pending_heading is not None:
            headings.append(Heading(start=start, text=pending_heading, level=pending_heading_level))
            pending_heading = None
        if pending_para:
            paragraph_starts.append(start)
            pending_para = False
        cues.append(Segment(start=start, end=end, text=text))

    return VttDocument(
        cues=tuple(cues),
        headings=tuple(headings),
        title=title,
        paragraph_starts=tuple(paragraph_starts),
    )


def _is_note(line: str) -> bool:
    """True when the line is a WebVTT `NOTE` block header — the keyword as a whole token,
    not merely a prefix (`NOTEBOOK` is a cue identifier, not a comment)."""
    return line == "NOTE" or line.startswith(("NOTE ", "NOTE\t"))


def _blocks(text: str) -> list[list[str]]:
    """The file split into blocks: runs of non-blank lines separated by blank lines, with
    each block's lines kept in order. Blank runs of any length separate blocks."""
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in text.splitlines():
        if line.strip():
            current.append(line)
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def _parse_timing(line: str) -> tuple[float, float]:
    """The start and end seconds from a `start --> end [settings]` timing line. Cue settings
    after the end time (a position or alignment) are ignored. Raises ValueError if either
    side is not a timestamp."""
    left, _, right = line.partition("-->")
    right_tokens = right.split()  # the end timestamp, then any cue settings
    return _parse_timestamp(left.strip()), _parse_timestamp(right_tokens[0] if right_tokens else "")


def _parse_timestamp(stamp: str) -> float:
    """Seconds from a WebVTT timestamp, `HH:MM:SS.mmm` or the `MM:SS.mmm` short form the
    spec also allows. Raises ValueError on anything else, including a non-finite value
    (`inf`/`nan`), which `float()` would otherwise accept and which would later serialize to
    JSON a browser cannot parse."""
    parts = stamp.split(":")
    if len(parts) == 3:
        hours, minutes, seconds = parts
    elif len(parts) == 2:
        hours, minutes, seconds = "0", parts[0], parts[1]
    else:
        raise ValueError(f"not a WebVTT timestamp: {stamp!r}")
    value = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    if not math.isfinite(value):
        raise ValueError(f"not a finite WebVTT timestamp: {stamp!r}")
    return value
