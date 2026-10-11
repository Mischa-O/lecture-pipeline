# video-to-transcript — specification

A command-line tool that turns videos and audio recordings into transcripts. Point it at
one media file or a directory of them; for each file it writes a `.json` file (text with
timestamps) and a `.md` file (the text alone) next to the source. A separate Claude skill
in this repo reads that output and produces a corrected, readable final transcript.

This document is the contract for the implementation. An engineer can build the tool
from this file without further questions.

## Scope

In scope:

- A CLI that accepts a single media file (video or audio) or a directory.
- Transcription with [faster-whisper](https://github.com/SYSTRAN/faster-whisper),
  local, at a language the caller sets.
- Two output files per input: segment-level JSON and plain-text Markdown.
- Skipping inputs that already have output, with a flag to force redo.
- An in-repo Claude skill, `transcript-cleanup`, that corrects a transcript and turns it
  into a readable Markdown document (punctuation and paragraphs restored, headings added
  where they help).

Out of scope (named so a reviewer can hold the build to it):

- Word-level timestamps and speaker labels. Output is segment-level only.
- Language auto-detection. The tool never detects the language; it uses `--language`,
  which defaults to `en`.
- Any cloud transcription service. Transcription is local.
- Translation. Output is in the spoken language.

## Platform

The target machine is an Apple Silicon Mac. faster-whisper runs on the CPU through
CTranslate2; there is no GPU path on this hardware. The default compute type is `int8`,
which is the fastest CPU option and accurate enough for a draft that the cleanup skill
later corrects.

## Prerequisites

- Python 3.10 or newer. The environment is managed with [uv](https://docs.astral.sh/uv/):
  dependencies are declared in `pyproject.toml`, locked in `uv.lock`, and installed by
  `uv sync`. A committed `.python-version` pins the interpreter uv uses.
- The `faster-whisper` package. Installing it pulls in CTranslate2 and PyAV. PyAV is
  capped (see the note in `pyproject.toml`): faster-whisper calls a PyAV argument that a
  later PyAV removed.
- `tqdm`, which draws the transcription progress bar.

A separate system `ffmpeg` binary is **not** required. faster-whisper decodes audio
through PyAV, whose pip wheel bundles the ffmpeg libraries; PyAV reads the audio track
straight from a video container and decodes a plain audio file directly. Do not add a
system-ffmpeg check; it would reject a machine on which the tool works.

The first transcription downloads the chosen model to the Hugging Face cache
(`~/.cache/huggingface`). That first run needs network access; later runs are offline.

## Command-line interface

```
video-to-transcript <path> [--language LANG] [--model NAME] [--force]
                           [--compute-type TYPE]
```

Also runnable as `python -m video_to_transcript <path> ...`.

| Argument | Default | Meaning |
|---|---|---|
| `<path>` | — | A media file, or a directory searched recursively for media files. Required. |
| `--language` | `en` | The spoken language, as an ISO 639-1 code (`en`, `de`, …). Passed straight to faster-whisper; no detection. |
| `--model` | `small` | A faster-whisper model name, for example `tiny`, `base`, `small`, `medium`, `large-v3`. The list is illustrative, not closed: the value passes to faster-whisper, which validates it. Larger is more accurate and slower. |
| `--force` | off | Transcribe even when output already exists. |
| `--compute-type` | `int8` | CTranslate2 compute type. `int8` is the CPU default; exposed for tuning. |

### Files that count as media

A directory walk treats a file as media when its extension, lowercased, is one of:

- Video: `.mp4`, `.mov`, `.mkv`, `.avi`, `.webm`, `.m4v`.
- Audio: `.mp3`, `.m4a`, `.wav`, `.flac`, `.aac`, `.ogg`, `.opus`, `.wma`.

A single file passed directly is transcribed whatever its extension. Dotfiles and
dot-directories (names starting with `.`, including macOS `._` companions) are skipped
during a directory walk.

### Skip logic

For an input `clip.mp4`, output is `clip.json` and `clip.md` in the same directory. If
both already exist, the input is skipped and a line says so. `--force` transcribes it
again and overwrites both. If only one of the two exists, the input is not skipped.

Output names come from the input's stem, so two inputs with the same stem in one
directory (`clip.mp4` and `clip.wav`) would map to the same `clip.json` and `clip.md`.
The tool detects this collision and fails with one line naming the two inputs, rather
than overwrite one transcript with the other.

## Output

### JSON — `clip.json`

One object per input, UTF-8, two-space indented:

```json
{
  "source": "clip.mp4",
  "language": "en",
  "model": "small",
  "duration_seconds": 372.5,
  "generated_at": "2026-10-10T22:30:00Z",
  "tool_version": "0.1.0",
  "segments": [
    { "start": 0.0, "end": 4.8, "text": "The first thing spoken." },
    { "start": 4.8, "end": 9.1, "text": "The next thing spoken." }
  ]
}
```

- `source`: the input file's filename, no directory.
- `language`, `model`: the values used, so the output records how it was made.
- `duration_seconds`: audio length faster-whisper reports, rounded to one decimal.
- `generated_at`: UTC, ISO 8601.
- `tool_version`: this tool's version. The version lives only in `pyproject.toml`;
  `video_to_transcript.__version__` and this field both read it through
  `importlib.metadata.version("video-to-transcript")`, so there is one copy.
- `segments`: faster-whisper's segments in order. `start` and `end` are seconds from the
  start of the audio, written as faster-whisper reports them, not rounded. `text` is
  trimmed of leading and trailing spaces, and a segment left empty by that trim is
  dropped.

### Markdown — `clip.md`

The spoken text, nothing else, UTF-8: no timestamps, no heading, no metadata. Segment
texts are joined into paragraphs. A new paragraph (one blank line) starts when the gap
between one segment's `end` and the next segment's `start` is more than two seconds;
otherwise the next segment's text is appended to the current paragraph with a single
space. The file ends with one newline, except a transcript with no speech, which is an
empty file.

This file is the raw draft. The `transcript-cleanup` skill produces the readable final
version.

## Behavior and failure

For each input the tool prints a line: `transcribing` when it starts, then `done (N
segments)` when it finishes, or `skipped` when the output already exists. It processes a
directory in sorted path order, so runs are repeatable. A file it cannot transcribe (a
corrupt or unsupported file) prints a `failed` line and the run moves on to the next one;
the command exits non-zero if any file failed.

Before the first file is transcribed, the tool prints one line that it is loading the
model and that the first run downloads it — so the wait during a first-run download is
explained rather than silent. The line prints only when a file needs the model,
not on an all-skipped run.

While a file is transcribing, the tool shows a progress bar that advances by audio
position (the latest segment's `end` over the reported duration), so a long file has a
moving indicator instead of a silent wait. The bar is drawn with `tqdm` on standard error,
and **only when standard error is a terminal**: when output is redirected or piped, no bar
is written, so it never appears in captured output or the transcript files. The per-file
`transcribing`/`done` lines print in both cases.

It checks its prerequisites before using them and fails with one plain line naming what
is wrong and the single action that fixes it — never a raw traceback:

- The input path does not exist → name the path.
- `faster-whisper` is not importable → say to install the project (`uv sync`).
- `faster-whisper`'s language table has moved (a version past the pin) → say the tool
  needs an update.
- The path is a directory containing no media files → say no audio or video files were
  found under it.
- `--language` is not a code faster-whisper accepts → say so in one line.
- The model cannot be loaded (an unknown model name, or no network for the first-run
  download) → name both causes, with example model names (`tiny`, `base`, `small`,
  `medium`, `large-v3`). faster-whisper gives no reliable signal to tell the two apart,
  so the tool names both rather than guess.

A model that is cached is loaded; one that is not is downloaded on first use, not an
error.

## Project layout

```
video-to-transcript/
├── CLAUDE.md                 # how to work in this repo
├── SPEC.md                   # this file
├── pyproject.toml            # package metadata, deps, console-script entry point
├── uv.lock                   # the locked dependency set
├── .python-version           # the interpreter uv uses
├── .gitignore
├── .claude/
│   └── skills/
│       └── transcript-cleanup/
│           └── SKILL.md      # the cleanup skill (see "The cleanup skill")
├── src/
│   └── video_to_transcript/
│       ├── __init__.py       # __version__, read from package metadata
│       ├── __main__.py       # enables `python -m video_to_transcript`
│       ├── cli.py            # arguments, media discovery, per-file orchestration, messages
│       ├── transcribe.py     # faster-whisper call → Transcript
│       ├── transcript.py     # the Segment and Transcript data shapes
│       ├── output.py         # write the JSON and the Markdown
│       └── errors.py         # TranscriptError, the one user-facing failure type
└── tests/
    ├── test_output.py        # paragraph-break rule and JSON shape
    ├── test_discovery.py     # media discovery, stem collisions, skip logic
    ├── test_transcribe.py    # segment cleaning (trim and drop empty)
    └── test_cli.py           # CLI orchestration: transcribe, skip, force, errors
```

Keep the layers separate:

- `transcribe.py` knows faster-whisper and nothing about files.
- `output.py` knows the file formats, the output names, and nothing about faster-whisper.
- `transcript.py` holds the `Segment` and `Transcript` shapes; `transcribe.py` and
  `output.py` both depend on it.
- `cli.py` joins them and owns every message the user sees.

## Safety

Media files are untrusted input. Two rules follow:

- Never build a shell command from a filename. Call faster-whisper and PyAV through their
  Python APIs, and if a subprocess is ever needed, pass arguments as a list, never
  `shell=True`.
- Decoding is PyAV's job. The tool does not parse container internals itself.

## The cleanup skill

`.claude/skills/transcript-cleanup/SKILL.md` defines a Claude skill that reads an input's
`.json` (and `.md` if present) and writes `clip.clean.md`: the transcript with misheard
words corrected from context; punctuation, paragraphs, and line breaks restored; topic
headings added; and filler removed, while keeping what the speaker actually said. A coding
agent that can delegate may clean many files in parallel with smaller models to save
time and cost, but need not. The skill is the second step and is optional — the tool
above produces usable output on its own. The skill's own file is its contract; this
section only places it in the pipeline.
