# CLAUDE.md

Guidance for Claude Code working in this repository.

## What this repo is

`video-to-transcript` turns videos and audio recordings into transcripts. The
command-line tool transcribes each media file locally with faster-whisper and writes two
files beside it: a `.json` with segment timestamps and text, and a `.md` with the text
alone. A Claude skill in this repo, `transcript-cleanup`, then corrects the transcript,
restores its punctuation and paragraphs, and adds headings. It writes a readable final
`.md`.

`SPEC.md` is the full contract for the tool. Read it before changing behavior.

## Commits

Every commit in this repo must be authored and committed with this identity:

- Name: `Mischa-O`
- Email: `62219796+Mischa-O@users.noreply.github.com`

The repository's stored git config must not be changed. Set the identity per command
instead, so the global config stays untouched:

```
git -c user.name='Mischa-O' -c user.email='62219796+Mischa-O@users.noreply.github.com' \
    commit -m "message"
```

End commit messages with:

```
Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

End pull request descriptions with:

```
🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

## Pushing

The remote `origin` is `github.com/Mischa-O/video-to-transcript`. Push with `git push`.
If the SSH remote cannot authenticate, push over HTTPS without changing the stored remote:

```
git push https://github.com/Mischa-O/video-to-transcript.git <branch>
```

Branch names: `mischa-o/<description-with-dashes>/<YYYY-MM-DD>`.

## Setup

The project uses [uv](https://docs.astral.sh/uv/). One command creates the environment
from `uv.lock`:

```
uv sync
```

That installs faster-whisper, which brings CTranslate2 and PyAV. No separate `ffmpeg`
install is needed: PyAV bundles the ffmpeg libraries and reads audio from video files or
plain audio files. The first transcription downloads the model to `~/.cache/huggingface`
and needs network access; later runs are offline.

## Running the tool

```
uv run video-to-transcript /path/to/media --language en
uv run video-to-transcript talk.mp3 --language de --model medium
uv run video-to-transcript /path/to/media --force   # redo existing output
```

A path may be a single media file (video or audio) or a directory searched recursively.
The tool writes output next to each file: `clip.mp4` → `clip.json` + `clip.md`. A file
that already has both output files is skipped unless `--force` is given; a file missing
either one is re-processed. See `SPEC.md` for every flag and the output format.

On a terminal, a progress bar advances by audio position while a file transcribes; when
output is piped or redirected, no bar is drawn. Before the first file, a one-line notice
says the model is loading and the first run downloads it.

## The cleanup step

After transcription, correct a transcript by invoking the `transcript-cleanup` skill on a
file's output. It reads the `.json` and writes `clip.clean.md` — the text with misheard
words fixed from context, punctuation and paragraphs restored, and headings added. The
skill's instructions live in `.claude/skills/transcript-cleanup/SKILL.md`.

## Tests

```
uv run pytest
```

The tests cover the pure logic (the Markdown paragraph rule, the JSON shape, media
discovery, stem collisions, skip logic). Transcription itself is proven by running the
tool on a real clip, not mocked.

## Conventions

- Python, `src/` layout, package `video_to_transcript`. Keep the layers separate:
  transcription knows faster-whisper, output knows the file formats, the CLI joins them
  and owns every message the user reads.
- No system-`ffmpeg` check anywhere. PyAV provides the decoder; a check for a system
  binary would reject a working machine.
- Fail with one plain line that names what is missing and the fix, never a traceback.
- Write to the `plain` standard: short, concrete, no filler. This file is held to it too.
