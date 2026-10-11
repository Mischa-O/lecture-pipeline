"""Write a transcript to its two files, and own their names. Knows file formats and
paths, not faster-whisper."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .transcript import Segment, Transcript

# A silence longer than this between segments starts a new paragraph in the Markdown.
PARAGRAPH_GAP_SECONDS = 2.0


def output_paths(media: Path) -> tuple[Path, Path]:
    """The `.json` and `.md` paths for a media file. Raises ValueError for a name with no
    stem to attach a suffix to (`.` or an empty string); a defensive guard, unreachable
    for a real media file."""
    try:
        return media.with_suffix(".json"), media.with_suffix(".md")
    except ValueError as error:
        raise ValueError(f"cannot form an output name from '{media.name}'") from error


def write_transcript(transcript: Transcript, media: Path) -> None:
    """Write `<stem>.json` and `<stem>.md` next to the media file, as a pair: either both
    are updated or neither is, so a later run never skips a fresh JSON beside a stale MD."""
    json_path, md_path = output_paths(media)
    _refuse_symlink(json_path)
    _refuse_symlink(md_path)  # check both before writing either
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    data = build_json(
        transcript, source=media.name, generated_at=generated_at, tool_version=__version__
    )
    json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    try:
        md_path.write_text(render_markdown(transcript.segments), encoding="utf-8")
    except OSError:
        json_path.unlink(missing_ok=True)  # don't leave the fresh JSON without its MD
        raise


def _refuse_symlink(path: Path) -> None:
    """Never write through a symlink, so output lands inside the directory the caller
    named even if a file of the output's name was planted there as a symlink."""
    if path.is_symlink():
        raise ValueError(f"refusing to write through the symlink {path}")


def build_json(
    transcript: Transcript, *, source: str, generated_at: str, tool_version: str
) -> dict[str, object]:
    return {
        "source": source,
        "language": transcript.language,
        "model": transcript.model,
        "duration_seconds": round(transcript.duration_seconds, 1),
        "generated_at": generated_at,
        "tool_version": tool_version,
        "segments": [
            {"start": s.start, "end": s.end, "text": s.text} for s in transcript.segments
        ],
    }


def render_markdown(segments: tuple[Segment, ...]) -> str:
    """Join the segment texts into paragraphs, splitting on a long silence. A transcript
    with no segments yields an empty string (an empty file)."""
    if not segments:
        return ""
    paragraphs: list[str] = []
    current = [segments[0].text]
    for previous, segment in zip(segments, segments[1:]):
        if segment.start - previous.end > PARAGRAPH_GAP_SECONDS:
            paragraphs.append(" ".join(current))
            current = [segment.text]
        else:
            current.append(segment.text)
    paragraphs.append(" ".join(current))
    return "\n\n".join(paragraphs) + "\n"
