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
        ]
    )
    assert [(s.start, s.end, s.text) for s in result] == [
        (0.0, 1.0, "hello"),
        (3.0, 4.0, "world"),
    ]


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
