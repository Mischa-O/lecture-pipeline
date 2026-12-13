"""The data a transcript is, with no knowledge of faster-whisper or of files.

Both transcribe.py (which produces it) and output.py (which writes it) depend on this
module; it depends on neither, so the dependency arrows point one way.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Segment:
    start: float  # seconds from the start of the audio
    end: float
    text: str


@dataclass(frozen=True)
class Transcript:
    language: str
    model: str
    duration_seconds: float
    segments: tuple[Segment, ...]


@dataclass(frozen=True)
class Heading:
    """A section title the cleanup skill placed at a point in time, so the viewer can show
    it above the cue that starts the section. `start` is that cue's start in seconds; `level`
    is 2 for a `NOTE heading:` section title and 3 for a `NOTE subheading:` within a section."""

    start: float
    text: str
    level: int = 2


@dataclass(frozen=True)
class VttDocument:
    """A parsed WebVTT file as the viewer reads it: the cues in order, the section headings
    the cleanup skill left in `NOTE` blocks, an optional document title from a `NOTE title:`
    block, and the start times of cues that open a new paragraph (from `NOTE para` markers).
    A raw (uncleaned) transcript simply has no headings, title, or paragraph marks."""

    cues: tuple[Segment, ...]
    headings: tuple[Heading, ...]
    title: str | None
    paragraph_starts: tuple[float, ...] = ()
