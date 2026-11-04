"""The `transcript-viewer` command: turn transcripts into HTML viewers. Point it at one
media file to build that recording's page, or at a folder to build a page for every
recording in it and one searchable overview page (`index.html`) across them all. Like the
transcription command, this is an entry point: it parses arguments, finds the media, and
prints one line per file; every other part raises `TranscriptError`, which this module
alone prints.

The overview is rebuilt from whatever transcripts the folder holds now, so dropping in a new
recording and re-running adds it to the overview without touching the rest."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .discovery import first_stem_collision, media_under
from .errors import TranscriptError, one_line
from .output import read_vtt, transcript_source, viewer_path, write_viewer
from .transcript import VttDocument
from .viewer import CollectionEntry, render_collection_page, render_video_page

_OVERVIEW_NAME = "index.html"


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
        prog="transcript-viewer",
        description="Build an HTML viewer (player plus transcript) from a .vtt transcript.",
    )
    parser.add_argument(
        "path", type=Path, help="A media file, or a folder of recordings searched recursively."
    )
    parser.add_argument(
        "--force", action="store_true", help="Rebuild a viewer even when its .html already exists."
    )
    parser.add_argument(
        "--title",
        help="The page heading (the folder's or recording's name by default).",
    )
    return parser.parse_args(argv)


def _run(args: argparse.Namespace) -> None:
    path: Path = args.path
    media = media_under(path)

    collision = first_stem_collision(media)
    if collision is not None:
        first, second = collision
        raise TranscriptError(
            f"two recordings would write the same viewer in {first.parent}: "
            f"{first.name} and {second.name}. Rename one of them."
        )

    is_folder = path.is_dir()
    if is_folder:
        _refuse_overview_collision(path, media)

    entries: list[CollectionEntry] = []
    failures = 0
    for item in media:
        try:
            source = transcript_source(item)
            if source is None:
                # In a folder, a recording with no transcript yet is left for a later run;
                # a single file named directly with no transcript is nothing to build.
                if is_folder:
                    print(f"{item}: no transcript yet (transcribe and clean it first)", flush=True)
                    continue
                raise TranscriptError(f"{item} has no transcript yet; transcribe and clean it first.")
            document = read_vtt(source)
            # In a folder, --title names the overview, not every recording, so each page
            # keeps its own title; a single named file passed with --title uses it verbatim.
            page_title = args.title if (not is_folder and args.title) else _display_title(item, document)
            _build_video_page(item, document, args.force, page_title)
            if is_folder:
                # Append only after the page is built, so a page whose write failed is not
                # listed on the overview as a link to a file that was never written.
                entries.append(_collection_entry(path, item, document))
        except TranscriptError:
            raise  # a prerequisite failure (e.g. the single-file case above) stops the run
        except Exception as error:
            # A transcript is untrusted (see SPEC "Safety"): a non-UTF-8 or unreadable
            # .vtt, or a planted symlink at the .html, can raise any error type. Report
            # this file and keep going, so one bad input does not abort a whole folder.
            print(f"{item}: failed ({one_line(error)})", file=sys.stderr, flush=True)
            failures += 1

    if is_folder and entries:
        _build_overview(path, entries, args)
    elif is_folder and not failures:
        # Media was found but none had a transcript; failures are reported separately below.
        raise TranscriptError(
            f"no transcripts found under {path}; transcribe and clean the recordings first."
        )

    if failures:
        raise TranscriptError(f"{failures} viewer(s) could not be built; see above.")


def _display_title(media: Path, document: VttDocument) -> str:
    """The recording's heading: its filename stem, and — when the cleaned transcript carries a
    `NOTE title:` — the stem, a colon, then that title (`Lecture05: ARM CCA…`), so a page and
    its overview entry name both the file and its subject. A recording with no cleaned title
    shows its stem alone. The viewer renders the string as given; the prefix is decided here."""
    return f"{media.stem}: {document.title}" if document.title else media.stem


def _build_video_page(media: Path, document: VttDocument, force: bool, title: str) -> None:
    page = viewer_path(media)
    if not force and page.exists():
        print(f"{media}: skipped (viewer already built)", flush=True)
        return
    write_viewer(render_video_page(document, media.name, title), page)
    print(f"{media}: built {page.name}", flush=True)


def _build_overview(root: Path, entries: list[CollectionEntry], args: argparse.Namespace) -> None:
    overview = root / _OVERVIEW_NAME
    title = args.title or root.resolve().name or "Transcripts"
    try:
        write_viewer(render_collection_page(entries, title), overview)
    except (OSError, ValueError) as error:
        raise TranscriptError(f"could not write the overview page {overview}: {one_line(error)}") from error
    count = len(entries)
    print(f"{overview}: built overview of {count} recording{'s' if count != 1 else ''}", flush=True)


def _collection_entry(root: Path, media: Path, document: VttDocument) -> CollectionEntry:
    """One recording's entry on the overview page, with the video and its per-video page named
    relative to the overview (which sits at `root`), using forward slashes so the links work
    from a browser on any operating system."""
    return CollectionEntry(
        title=_display_title(media, document),
        video=media.relative_to(root).as_posix(),
        page=viewer_path(media).relative_to(root).as_posix(),
        document=document,
    )


def _refuse_overview_collision(root: Path, media: list[Path]) -> None:
    """Fail if a recording in the folder's top level is named `index`, because its page and
    the overview page would both be `index.html` and one would overwrite the other."""
    overview = root / _OVERVIEW_NAME
    clash = next((m for m in media if viewer_path(m) == overview), None)
    if clash is not None:
        raise TranscriptError(
            f"the recording {clash.name} would overwrite the overview page {_OVERVIEW_NAME}; "
            "rename it."
        )
