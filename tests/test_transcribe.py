from pathlib import Path
from types import SimpleNamespace

import pytest

from video_to_transcript.errors import TranscriptError
from video_to_transcript.transcribe import Transcriber, _clean_segments


def raw(start: float, end: float, text: str) -> SimpleNamespace:
    """A stand-in for a faster-whisper segment: it has start, end, and text."""
    return SimpleNamespace(start=start, end=end, text=text)


def test_clean_segments_strips_text_and_drops_empty_in_order():
    result = _clean_segments(
        [
            raw(0.0, 1.0, "  hello  "),
            raw(1.0, 2.0, "   "),
            raw(2.0, 3.0, ""),
            raw(3.0, 4.0, " world"),
        ],
        total_seconds=4.0,
    )
    assert [(s.start, s.end, s.text) for s in result] == [
        (0.0, 1.0, "hello"),
        (3.0, 4.0, "world"),
    ]


def test_clean_segments_reports_progress_for_every_segment_including_empty():
    calls: list[tuple[float, float]] = []
    _clean_segments(
        [raw(0.0, 1.0, "a"), raw(1.0, 2.5, "   "), raw(2.5, 4.0, "b")],
        total_seconds=4.0,
        progress=lambda done, total: calls.append((done, total)),
    )
    # One report per raw segment (empty included), each the segment's end and the total.
    assert calls == [(1.0, 4.0), (2.5, 4.0), (4.0, 4.0)]


def test_transcribe_threads_duration_and_progress_into_clean_segments(monkeypatch):
    import faster_whisper

    calls: list[tuple[float, float]] = []

    class FakeModel:
        def transcribe(self, path, language):
            segments = iter([raw(0.0, 1.0, "a"), raw(1.0, 2.5, "  "), raw(2.5, 4.0, "b")])
            return segments, SimpleNamespace(duration=10.0)

    monkeypatch.setattr(faster_whisper, "WhisperModel", lambda *a, **k: FakeModel())
    transcriber = Transcriber("small", "int8")
    transcript = transcriber.transcribe(
        Path("x.mp3"), language="en", progress=lambda done, total: calls.append((done, total))
    )
    # The reported duration reaches the Transcript, and the segments are cleaned (empty dropped).
    assert transcript.duration_seconds == 10.0
    assert transcript.model == "small"
    assert [(s.start, s.end, s.text) for s in transcript.segments] == [
        (0.0, 1.0, "a"),
        (2.5, 4.0, "b"),
    ]
    # Progress is reported per raw segment (the empty one included), each carrying the duration.
    assert calls == [(1.0, 10.0), (2.5, 10.0), (4.0, 10.0)]


def test_model_load_failure_becomes_a_plain_error_carrying_the_cause(monkeypatch):
    import faster_whisper

    def boom(*args, **kwargs):
        raise ValueError("disk on fire")  # a distinctive cause to prove it is wrapped

    monkeypatch.setattr(faster_whisper, "WhisperModel", boom)
    with pytest.raises(TranscriptError) as excinfo:
        Transcriber("bogus", "int8")
    message = str(excinfo.value)
    assert "could not load the model 'bogus'" in message
    assert "disk on fire" in message  # the injected cause reached the user line
