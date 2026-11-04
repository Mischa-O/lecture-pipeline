"""The `transcript-slides` command: the deterministic slide-deck helpers the `distill-lecture`
skill drives. `text` dumps each slide's text as JSON for the skill to read; `annotate` writes
the deck with a notes page after each slide, from the per-slide notes the skill produced. Like
the other entry points, it parses arguments, prints one line per run, and is the only place
its `TranscriptError`s are printed."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .errors import TranscriptError, one_line
from .output import annotated_pdf_path
from .slides import read_slide_texts, slide_count, write_annotated_pdf


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        args.run(args)
    except TranscriptError as error:
        print(str(error), file=sys.stderr)
        return 1
    except Exception as error:
        # An untrusted PDF or notes file can make pypdf or reportlab raise any error type;
        # report one plain line, never a traceback — the same net cli.py and viewer_cli.py
        # carry for untrusted media (ruff BLE001 reports all three; intentional).
        print(f"{args.pdf}: failed ({one_line(error)})", file=sys.stderr)
        return 1
    return 0


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="transcript-slides",
        description="Read a lecture deck's per-slide text, or write the deck annotated with notes.",
    )
    sub = parser.add_subparsers(required=True)

    text = sub.add_parser("text", help="Print each slide's text as JSON (for the distill skill).")
    text.add_argument("pdf", type=Path, help="The slide deck PDF.")
    text.set_defaults(run=_run_text)

    annotate = sub.add_parser("annotate", help="Write the deck with a notes page after each slide.")
    annotate.add_argument("pdf", type=Path, help="The slide deck PDF.")
    annotate.add_argument(
        "--notes", type=Path, required=True,
        help='A JSON list of {"slide": N, "notes": "..."} objects, one per annotated slide.',
    )
    annotate.add_argument(
        "--out", type=Path, default=None,
        help="Where to write the annotated PDF (default: the deck's <stem>.annotated.pdf).",
    )
    annotate.add_argument(
        "--force", action="store_true", help="Rebuild even when the annotated PDF already exists.",
    )
    annotate.set_defaults(run=_run_annotate)

    return parser.parse_args(argv)


def _run_text(args: argparse.Namespace) -> None:
    slides = [{"slide": i + 1, "text": text} for i, text in enumerate(read_slide_texts(args.pdf))]
    json.dump(slides, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


def _run_annotate(args: argparse.Namespace) -> None:
    out = args.out or annotated_pdf_path(args.pdf)
    if out.exists() and not args.force:
        print(f"{args.pdf}: skipped (already built)", flush=True)
        return
    notes = _load_notes(args.notes, slide_count(args.pdf))
    written = write_annotated_pdf(args.pdf, notes, out)
    print(f"{args.pdf}: built {written.name}", flush=True)


def _load_notes(path: Path, count: int) -> list[str]:
    """The per-slide notes as a list of `count` strings (empty where a slide has none), read
    from a JSON list of `{"slide": N, "notes": "..."}` objects. Every shape error is one plain
    line naming what is wrong, never a traceback."""
    if not path.exists():
        raise TranscriptError(f"no such notes file: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError) as error:
        raise TranscriptError(f"could not read the notes file {path.name}: {one_line(error)}") from error
    if not isinstance(raw, list):
        raise TranscriptError('the notes file must be a JSON list of {"slide": N, "notes": "..."} objects.')

    notes = [""] * count
    for entry in raw:
        if not isinstance(entry, dict) or "slide" not in entry:
            raise TranscriptError('each notes entry must be an object with a whole-number "slide".')
        number = entry["slide"]
        # bool is an int subclass and a float like 1.9 would silently truncate, so take only a
        # real integer; otherwise the note would be misrouted with no error.
        if isinstance(number, bool) or not isinstance(number, int):
            raise TranscriptError(f'the "slide" in a notes entry must be a whole number, not {number!r}.')
        text = entry.get("notes", "")
        if not isinstance(text, str):
            raise TranscriptError(f"the notes for slide {number} must be a string.")
        if not 1 <= number <= count:
            raise TranscriptError(f"a notes entry names slide {number}, but the deck has {count} slide(s).")
        notes[number - 1] = text
    return notes
