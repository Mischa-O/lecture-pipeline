"""The command line: parse arguments, find the media, run the model once over all of it,
and print one line per file. The only module that prints to the user."""

from __future__ import annotations

import argparse
import math
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .errors import TranscriptError, one_line
from .output import output_paths, write_transcript
from .transcribe import ProgressCallback, Transcriber, supported_languages

VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"})
AUDIO_EXTENSIONS = frozenset({".mp3", ".m4a", ".wav", ".flac", ".aac", ".ogg", ".opus", ".wma"})
MEDIA_EXTENSIONS = VIDEO_EXTENSIONS | AUDIO_EXTENSIONS

# The progress bar's layout, used only when the audio duration is known: a percentage, the
# bar, the audio position, and elapsed/remaining time. Its {total}/{percentage} fields need
# a real number, so a file that reports no usable duration falls back to tqdm's default.
_BAR_FORMAT = "  {percentage:3.0f}%|{bar}| {n:.0f}/{total:.0f}s audio [{elapsed}<{remaining}]"


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        _run(args)
    except TranscriptError as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="video-to-transcript",
        description="Transcribe videos and audio to timestamped JSON and plain-text Markdown.",
    )
    parser.add_argument(
        "path", type=Path, help="A media file, or a directory searched recursively."
    )
    parser.add_argument(
        "--language", default="en", help="Spoken language as an ISO 639-1 code (default: en)."
    )
    parser.add_argument(
        "--model", default="small", help="faster-whisper model name (default: small)."
    )
    parser.add_argument(
        "--force", action="store_true", help="Transcribe even when output already exists."
    )
    parser.add_argument(
        "--compute-type",
        dest="compute_type",
        default="int8",
        help="Compute type for the model (default: int8; advanced).",
    )
    return parser.parse_args(argv)


def _run(args: argparse.Namespace) -> None:
    path: Path = args.path
    if not path.exists():
        raise TranscriptError(f"no such file or directory: {path}")

    media = find_media(path)
    if not media:
        raise TranscriptError(f"no audio or video files found under {path}")

    collision = first_stem_collision(media)
    if collision is not None:
        first, second = collision
        raise TranscriptError(
            f"two inputs would write the same transcript in {first.parent}: "
            f"{first.name} and {second.name}. Rename one of them."
        )

    _validate_language(args.language)

    # Load the model only when a file needs it, so an all-skipped re-run (or a wrong
    # --model on one) does not pay for or fail on a load it never uses.
    transcriber: Transcriber | None = None
    failures = 0
    for item in media:
        try:
            if not args.force and is_done(item):
                print(f"{item}: skipped (already transcribed)", flush=True)
                continue
            if transcriber is None:
                print(
                    f"loading the '{args.model}' model "
                    "(the first run downloads it, then it is cached)...",
                    flush=True,
                )
                transcriber = Transcriber(args.model, args.compute_type)
            print(f"{item}: transcribing", flush=True)
            with _transcription_progress() as report:
                transcript = transcriber.transcribe(
                    item, language=args.language, progress=report
                )
            write_transcript(transcript, item)
            count = len(transcript.segments)
            print(f"{item}: done ({count} segment{'s' if count != 1 else ''})", flush=True)
        except TranscriptError:
            raise  # a prerequisite or model-load failure stops the whole run
        except Exception as error:
            # Media is untrusted (see SPEC "Safety"): a corrupt or unsupported file can
            # make faster-whisper or PyAV raise any error type. Report this file and keep
            # going, so one bad input does not abort a whole directory.
            print(f"{item}: failed ({one_line(error)})", file=sys.stderr, flush=True)
            failures += 1

    if failures:
        raise TranscriptError(f"{failures} file(s) could not be transcribed; see above.")


@contextmanager
def _transcription_progress() -> Iterator[ProgressCallback | None]:
    """A progress callback that drives a tqdm bar on a terminal, or None when output is
    redirected, so a bar never appears in captured output or the transcript files. The bar
    is created on the first progress call, so a file that yields no segments draws none."""
    if not sys.stderr.isatty():
        yield None
        return
    from tqdm import tqdm

    bar: tqdm | None = None
    reported = 0.0

    def report(done: float, total: float) -> None:
        nonlocal bar, reported
        # A file may report no usable duration (0, negative, or non-finite). Without a real
        # total the bar shows position without a percentage, never the _BAR_FORMAT fields
        # that would then crash on a None total.
        known = total if total > 0 and math.isfinite(total) else None
        if bar is None:
            bar = tqdm(
                total=known,
                unit="s",
                bar_format=_BAR_FORMAT if known else None,
                leave=False,
            )
        if known:
            done = min(done, known)  # a final segment can end just past the reported length
        bar.update(done - reported)
        reported = done

    try:
        yield report
    finally:
        if bar is not None:
            bar.close()


def _validate_language(language: str) -> None:
    if language not in supported_languages():
        raise TranscriptError(
            f"'{language}' is not a language faster-whisper supports. "
            "Pass a code like en, de, fr, or es."
        )


def find_media(path: Path) -> list[Path]:
    """The media files to transcribe: the directory's media files in sorted path order,
    or the single file itself (transcribed whatever its extension). Directory symlinks
    are not followed, so output is never written outside the directory the user named."""
    if path.is_dir():
        found: list[Path] = []
        for directory, subdirs, names in os.walk(path, followlinks=False):
            subdirs[:] = [d for d in subdirs if not d.startswith(".")]  # don't descend .git, .Trash
            for name in names:
                if name.startswith("."):
                    continue  # skip dotfiles and macOS "._" AppleDouble companions
                candidate = Path(directory) / name
                if candidate.suffix.lower() in MEDIA_EXTENSIONS:
                    found.append(candidate)
        return sorted(found)
    return [path]


def first_stem_collision(paths: list[Path]) -> tuple[Path, Path] | None:
    """The first pair of inputs in one directory that share a stem, so would write the
    same `.json` and `.md`; None when every output name is unique."""
    seen: dict[tuple[Path, str], Path] = {}
    for path in paths:
        key = (path.parent, path.stem)
        if key in seen:
            return seen[key], path
        seen[key] = path
    return None


def is_done(media: Path) -> bool:
    """True when both output files already exist, so the input is skipped unless --force."""
    json_path, md_path = output_paths(media)
    return json_path.exists() and md_path.exists()
