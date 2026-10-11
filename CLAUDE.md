# CLAUDE.md

Guidance for Claude Code working in this repository.

## What this repo is

`video-to-transcript` turns videos and audio recordings into transcripts and an
interactive viewer. Two command-line tools and one Claude skill form a pipeline:

- `video-to-transcript` transcribes each media file locally with faster-whisper and writes
  a `.vtt` (WebVTT) beside it, with segment timestamps and text.
- The `transcript-pipeline` skill drives the whole flow and does the cleaning: it corrects
  the transcript, restores punctuation, paragraphs, and headings, and writes a cleaned
  `.clean.vtt` and a readable `.md`.
- `transcript-viewer` builds a self-contained `.html` viewer (player plus transcript) for
  each recording and one searchable `index.html` overview per folder.

Recordings are processed under `workspace/` (git-ignored, kept by `workspace/.gitkeep`).

`SPEC.md` is the full contract for both tools. Read it before changing behavior.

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
The tool writes output next to each file: `clip.mp4` → `clip.vtt`. A file that already has
its `.vtt` is skipped unless `--force` is given. See `SPEC.md` for every flag and the
output format.

On a terminal, a progress bar advances by audio position while a file transcribes; when
output is piped or redirected, no bar is drawn. Before the first file, a one-line notice
says the model is loading and the first run downloads it.

## Building the viewer

```
uv run transcript-viewer /path/to/media            # one file → clip.html
uv run transcript-viewer workspace/mycourse         # a folder → each clip.html + index.html
uv run transcript-viewer workspace/mycourse --force # rebuild existing pages
```

For a folder it writes `clip.html` next to each recording and one `index.html` overview
that searches across the folder. It reads `clip.clean.vtt` when present and falls back to
the raw `clip.vtt`. A page already built is skipped unless `--force`; the overview is
rebuilt every run, so a new recording appears in it without `--force`. See `SPEC.md`.

## The pipeline skill

The `transcript-pipeline` skill (`.claude/skills/transcript-pipeline/SKILL.md`) runs the
whole flow over `workspace/`: it works out which stage each file is at, transcribes a file
that has none (after asking whether to install the model here or on the user's own
machine), does the cleaning, and builds the viewers. The cleaning is the skill's judgment
step — it reads the `.vtt`, corrects it, and writes `clip.clean.vtt` (same cues, text
corrected, with `NOTE title:`/`NOTE heading:` markers the viewer shows as headings) and a
readable `clip.md`.

## Tests

```
uv run pytest
```

The tests cover the pure logic (the WebVTT rendering, media discovery, stem collisions,
skip logic). Transcription itself is proven by running the
tool on a real clip, not mocked.

## Conventions

- Python, `src/` layout, package `video_to_transcript`. Keep the layers separate — SPEC.md's
  "Keep the layers separate" lists each part. The rule that binds them: the two CLI entry
  points (`cli`, `viewer_cli`) own every message the user reads, and nothing imports a CLI.
- No system-`ffmpeg` check anywhere. PyAV provides the decoder; a check for a system
  binary would reject a working machine.
- Fail with one plain line that names what is missing and the fix, never a traceback.
- Write to the `plain` standard: short, concrete, no filler. This file is held to it too.
