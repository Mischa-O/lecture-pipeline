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
