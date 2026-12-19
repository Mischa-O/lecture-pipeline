# AGENTS.md

Operating guide for any coding agent working in this repository. Claude Code loads it
through `CLAUDE.md`; other agents read it directly.

This repo is agent-agnostic. Any agent — Claude Code, or your own framework pointed at a
local or remote model (for example a model served by LM Studio) — runs the pipeline by
following this file and the two procedure files it names. The command-line tools are
deterministic and do the mechanical work. The two judgment stages — cleaning a transcript
and distilling a lecture — are instructions an agent follows, written for a capable model;
a weaker model will produce weaker results, and nothing here checks its output.

## What this repo is

`lecture-pipeline` turns videos and audio recordings into transcripts, readable notes,
and an interactive viewer. Three command-line tools and two procedures form the
pipeline:

- `lecture-transcribe` transcribes each media file locally with faster-whisper and writes
  a `.vtt` (WebVTT) beside it, with segment timestamps and text.
- The `transcript-pipeline` procedure drives the whole flow and does the cleaning: it
  corrects the transcript, restores punctuation, paragraphs, and headings, and writes a
  cleaned `.clean.vtt` and a readable `.md`; it then runs the distill procedure where a deck
  exists, builds the viewers, and tidies raw inputs into a `raw/` subfolder.
- The `distill-lecture` procedure turns a lecture's slide deck (`clip.pdf`) and cleaned
  transcript into a dense `clip.digest.md` and an annotated deck `clip.annotated.pdf`.
- `lecture-slides` reads a deck's per-slide text and writes the annotated deck; the distill
  procedure drives it.
- `lecture-viewer` builds a self-contained `.html` viewer (player plus transcript) for
  each recording and one searchable `index.html` overview per folder.

Recordings are processed under `workspace/` (git-ignored except the bundled
`example-course/`, kept by `workspace/.gitkeep`).

`SPEC.md` is the full contract for the tools. Read it before changing behavior.

## The pipeline procedures

The two judgment stages live as procedure files, written as Claude skills but readable by
any agent as plain instructions:

- `.claude/skills/transcript-pipeline/SKILL.md` — drive the flow over `workspace/`: work out
  which stage each file is at, transcribe a file that has none, clean the transcript, run the
  distill procedure where a slide deck exists, build the viewers, tidy the raw inputs. The
  cleaning is the judgment step: read the `.vtt`, correct it, and write `clip.clean.vtt` (same
  cues, text corrected, with `NOTE title:`/`NOTE heading:`/`NOTE subheading:`/`NOTE para`
  markers the viewer shows as headings, sub-headings, and paragraph breaks) and a readable
  `clip.md`.
- `.claude/skills/distill-lecture/SKILL.md` — for a lecture with a slide deck, write a dense
  `clip.digest.md` and an annotated deck `clip.annotated.pdf`, driving `lecture-slides`.

Each file is its own contract; open it and follow it exactly. Each opens with a Claude-skill
frontmatter block (the `---` header Claude Code reads to load it as a skill); any other agent
skips that block and follows the body, which asks for no Claude-only tool — where a step could
spread lectures across parallel Claude Code subagents it marks that optional, with the
sequential path equally correct.

Codex and other tools that look for skills under `.agents/skills/` find the same two folders
there, symlinked to the canonical `.claude/skills/` folders above — one copy of each procedure.
In Codex, run `/skills` or let it pick one by `name`; in Claude Code they load automatically.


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
uv run lecture-transcribe /path/to/media --language en
uv run lecture-transcribe talk.mp3 --language de --model medium
uv run lecture-transcribe /path/to/media --force   # redo existing output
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
uv run lecture-viewer /path/to/media            # one file → clip.html
uv run lecture-viewer workspace/mycourse         # a folder → each clip.html + index.html
uv run lecture-viewer workspace/mycourse --force # rebuild existing pages
```

For a folder it writes `clip.html` next to each recording and one `index.html` overview
that searches across the folder. It reads `clip.clean.vtt` when present and falls back to
the raw `clip.vtt`. A page already built is skipped unless `--force`; the overview is
rebuilt every run, so a new recording appears in it without `--force`. See `SPEC.md`.

## Tests

```
uv run pytest
```

The tests cover the pure logic (the WebVTT rendering, media discovery, stem collisions,
skip logic). Transcription itself is proven by running the
tool on a real clip, not mocked.

## Conventions

- Python, `src/` layout, package `lecture_pipeline`. Keep the layers separate — SPEC.md's
  "Keep the layers separate" lists each part. The rule that binds them: the three CLI entry
  points (`cli`, `viewer_cli`, `slides_cli`) own every message the user reads, and nothing
  imports a CLI.
- No system-`ffmpeg` check anywhere. PyAV provides the decoder; a check for a system
  binary would reject a working machine.
- Fail with one plain line that names what is missing and the fix, never a traceback.
- Write to the `plain` standard: short, concrete, no filler. This file is held to it too.
