"""Find the media files under a path, and spot output-name collisions. Both command-line
entry points (transcription and the viewer builder) discover media the same way, so the
walk and its two guard rails (the path must exist and hold media) live here rather than
being copied into each one. Knows the filesystem; prints nothing, and raises only the one
user-facing error type."""

from __future__ import annotations

import os
from pathlib import Path

from .errors import TranscriptError

VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"})
AUDIO_EXTENSIONS = frozenset({".mp3", ".m4a", ".wav", ".flac", ".aac", ".ogg", ".opus", ".wma"})
MEDIA_EXTENSIONS = VIDEO_EXTENSIONS | AUDIO_EXTENSIONS


def media_under(path: Path) -> list[Path]:
    """The media files to process under `path`, or a `TranscriptError` naming the problem:
    the path does not exist, or it is a directory with no media in it. The shared opening
    both CLIs use before they do their own work."""
    if not path.exists():
        raise TranscriptError(f"no such file or directory: {path}")
    media = find_media(path)
    if not media:
        raise TranscriptError(f"no audio or video files found under {path}")
    return media


def find_media(path: Path) -> list[Path]:
    """The media files to process: the directory's media files in sorted path order, or the
    single file itself (taken whatever its extension). Directory symlinks are not followed,
    so work never reaches outside the directory the user named."""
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
    """The first pair of inputs in one directory that share a stem, so would write the same
    sibling output (`.vtt`, `.html`); None when every output name is unique."""
    seen: dict[tuple[Path, str], Path] = {}
    for path in paths:
        key = (path.parent, path.stem)
        if key in seen:
            return seen[key], path
        seen[key] = path
    return None
