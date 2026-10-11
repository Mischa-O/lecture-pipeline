import os
from pathlib import Path

from video_to_transcript.cli import is_done
from video_to_transcript.discovery import find_media, first_stem_collision


def touch(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")


def test_find_media_recurses_filters_and_sorts(tmp_path):
    touch(tmp_path / "b.mp4")
    touch(tmp_path / "sub" / "a.mp3")
    touch(tmp_path / "notes.txt")
    touch(tmp_path / "c.MOV")
    found = find_media(tmp_path)
    assert found == sorted([tmp_path / "b.mp4", tmp_path / "sub" / "a.mp3", tmp_path / "c.MOV"])
    assert tmp_path / "notes.txt" not in found


def test_find_media_skips_dotfiles_and_dot_directories(tmp_path):
    touch(tmp_path / "keep.mp3")
    touch(tmp_path / "._keep.mp3")  # macOS AppleDouble companion
    touch(tmp_path / ".hidden.mp3")  # a dotfile
    touch(tmp_path / ".git" / "inside.mp3")  # inside a dot-directory
    assert find_media(tmp_path) == [tmp_path / "keep.mp3"]


def test_find_media_does_not_follow_directory_symlinks(tmp_path):
    inside = tmp_path / "real"
    inside.mkdir()
    (inside / "inside.mp3").write_bytes(b"")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "escaped.mp3").write_bytes(b"")
    os.symlink(outside, inside / "link")
    found = find_media(inside)
    assert inside / "inside.mp3" in found
    assert not any(p.name == "escaped.mp3" for p in found)


def test_find_media_single_file_takes_any_extension(tmp_path):
    odd = tmp_path / "recording.xyz"
    touch(odd)
    assert find_media(odd) == [odd]


def test_first_stem_collision_flags_same_stem_in_one_directory(tmp_path):
    a, b = tmp_path / "clip.mp4", tmp_path / "clip.wav"
    assert first_stem_collision([a, b]) == (a, b)


def test_first_stem_collision_allows_same_stem_in_different_directories(tmp_path):
    a, b = tmp_path / "x" / "clip.mp4", tmp_path / "y" / "clip.wav"
    assert first_stem_collision([a, b]) is None


def test_is_done_requires_the_vtt_output(tmp_path):
    media = tmp_path / "clip.mp4"
    touch(media)
    assert is_done(media) is False
    (tmp_path / "clip.vtt").write_text("WEBVTT\n")
    assert is_done(media) is True

    # A leftover .json or .md from an older run does not count as done; only the .vtt does.
    other = tmp_path / "other.mp4"
    touch(other)
    (tmp_path / "other.md").write_text("x")
    (tmp_path / "other.json").write_text("{}")
    assert is_done(other) is False
