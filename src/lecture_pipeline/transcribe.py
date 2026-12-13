"""Transcription through faster-whisper. This is the only module that knows it exists.

faster-whisper is imported lazily inside the functions here, so a missing install is
reported as one plain line (see errors.TranscriptError) instead of an import-time
traceback.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path

from .errors import TranscriptError, one_line
from .transcript import Segment, Transcript

_INSTALL_HINT = "faster-whisper is not installed. Run: uv sync"
_EXAMPLE_MODELS = "tiny, base, small, medium, large-v3"

# Reports decoding progress: called after each segment with (seconds decoded so far,
# total audio seconds). The CLI supplies one that drives a progress bar; this module never
# prints, so the display stays in the one part that owns user output.
ProgressCallback = Callable[[float, float], None]


def supported_languages() -> frozenset[str]:
    """The language codes faster-whisper accepts. faster-whisper rejects an unknown code
    only deep inside transcribe(), after the slow model load, so the CLI checks the same
    set up front and fails with a plain line."""
    _require_faster_whisper()
    # _LANGUAGE_CODES is faster-whisper's own set, held in place by the faster-whisper pin
    # in pyproject.toml. If a later version moves it, say that plainly, not "not installed".
    try:
        from faster_whisper.tokenizer import _LANGUAGE_CODES
    except ImportError as error:
        raise TranscriptError(
            "this faster-whisper version changed its language table; update the tool."
        ) from error
    return frozenset(_LANGUAGE_CODES)


def _require_faster_whisper() -> None:
    try:
        import faster_whisper  # noqa: F401
    except ModuleNotFoundError as error:
        raise TranscriptError(_INSTALL_HINT) from error
    except ImportError as error:
        # Installed but won't load (e.g. a broken native dependency); don't say "install".
        raise TranscriptError(f"faster-whisper failed to load: {one_line(error)}") from error


class Transcriber:
    """Holds one loaded model and transcribes many files with it, so a directory run
    loads the model once rather than once per file."""

    def __init__(self, model_name: str, compute_type: str) -> None:
        _require_faster_whisper()
        from faster_whisper import WhisperModel

        self.model_name = model_name
        try:
            self._model = WhisperModel(model_name, device="cpu", compute_type=compute_type)
        except Exception as error:
            # faster-whisper gives no reliable signal to tell a bad model name from a
            # failed first-run download, so name both causes and append the real one.
            raise TranscriptError(
                f"could not load the model '{model_name}' ({one_line(error)}). Check it "
                f"is a real faster-whisper model (like {_EXAMPLE_MODELS}), and that the "
                "machine is online if this is its first run."
            ) from error

    def transcribe(
        self, path: Path, language: str, progress: ProgressCallback | None = None
    ) -> Transcript:
        # faster-whisper transcribes lazily: it returns a generator and reports the audio
        # duration up front, so draining the generator is where the work and the time go.
        segments_iter, info = self._model.transcribe(str(path), language=language)
        segments = _clean_segments(segments_iter, info.duration, progress)
        return Transcript(
            language=language,
            model=self.model_name,
            duration_seconds=info.duration,
            segments=segments,
        )


def _clean_segments(
    raw_segments: Iterable[object],
    total_seconds: float,
    progress: ProgressCallback | None = None,
) -> tuple[Segment, ...]:
    """Trim each segment's text, drop the empty ones, and keep order; faster-whisper can
    emit a blank or whitespace-only segment that carries no words and would otherwise
    become an empty cue in the WebVTT. Report progress by audio position after every
    segment, empty ones included, so a long file shows a moving bar instead of a silent
    wait."""
    cleaned: list[Segment] = []
    for raw in raw_segments:
        text = raw.text.strip()
        if text:
            cleaned.append(Segment(start=raw.start, end=raw.end, text=text))
        if progress is not None:
            progress(raw.end, total_seconds)
    return tuple(cleaned)
