"""Write a transcript to its WebVTT file, and own its name. Knows the WebVTT format and
the output path, not faster-whisper.

The cue syntax (the `WEBVTT` header, the `-->` timing line, and the `HH:MM:SS.mmm`
timestamps) follows the W3C WebVTT specification: https://www.w3.org/TR/webvtt1/."""

from __future__ import annotations

import os
from pathlib import Path

from .transcript import Segment, Transcript


def output_path(media: Path) -> Path:
    """The `.vtt` path for a media file. Raises ValueError for a name with no stem to
    attach a suffix to (`.` or an empty string); a defensive guard, unreachable for a real
    media file."""
    try:
        return media.with_suffix(".vtt")
    except ValueError as error:
        raise ValueError(f"cannot form an output name from '{media.name}'") from error


def write_transcript(transcript: Transcript, media: Path) -> None:
    """Write `<stem>.vtt` next to the media file. Refuses a symlinked output path, so the
    write never lands outside the directory the caller named even if a file of the output's
    name was planted there as a symlink, and writes through a temp file and an atomic rename
    so a failed or interrupted write never leaves a truncated `.vtt` that a later run would
    skip as already transcribed."""
    path = output_path(media)
    _refuse_symlink(path)
    _write_atomically(path, render_vtt(transcript.segments))


def _refuse_symlink(path: Path) -> None:
    """Reject a symlinked path; a write never follows a planted link out of the directory."""
    if path.is_symlink():
        raise ValueError(f"refusing to write through the symlink {path}")


def _write_atomically(path: Path, text: str) -> None:
    """Write `text` to `path` through a temp sibling and an atomic `os.replace`, so the
    output file either appears complete or not at all. The temp is a dotfile, which the
    directory walk skips, and is removed if the write fails."""
    tmp = path.with_name(f".{path.name}.tmp")
    _refuse_symlink(tmp)
    try:
        tmp.write_text(text, encoding="utf-8")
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
