# video-to-transcript — specification

Tooling that turns videos and audio recordings into transcripts and an interactive viewer.
Two command-line tools and one Claude skill form a pipeline:

- `video-to-transcript` transcribes a media file (or a directory of them) and writes a
  `.vtt` (WebVTT: the spoken text with timestamps) next to each source.
- The `transcript-pipeline` skill drives the flow and does the cleaning, producing a
  corrected `.clean.vtt` and a readable `.md`.
- `transcript-viewer` builds a self-contained `.html` viewer (a player beside the
  transcript) for each recording and one searchable overview per folder.

This document is the contract for the implementation. An engineer can build the tools
from this file without further questions.

## Scope

In scope:

- A CLI that accepts a single media file (video or audio) or a directory.
- Transcription with [faster-whisper](https://github.com/SYSTRAN/faster-whisper),
  local, at a language the caller sets.
- One output file per input: a WebVTT transcript with segment-level timestamps.
- Skipping inputs that already have output, with a flag to force redo.
- A second CLI, `transcript-viewer`, that builds a self-contained HTML viewer from a
  transcript: a per-recording page, and one searchable overview page per folder.
- An in-repo Claude skill, `transcript-pipeline`, that drives the flow over the `workspace/`
  folder and does the cleaning — correcting a transcript and turning it into a readable
  Markdown document (punctuation and paragraphs restored, headings added where they help).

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

For an input `clip.mp4`, output is `clip.vtt` in the same directory. If it already
exists, the input is skipped and a line says so. `--force` transcribes it again and
overwrites it.

Output names come from the input's stem, so two inputs with the same stem in one
directory (`clip.mp4` and `clip.wav`) would map to the same `clip.vtt`. The tool detects
this collision and fails with one line naming the two inputs, rather than overwrite one
transcript with the other.

## Output

### WebVTT — `clip.vtt`

One [WebVTT](https://www.w3.org/TR/webvtt1/) file per input, UTF-8. It starts with the
`WEBVTT` header line, then one cue per transcription segment, each a timestamp range and
the segment's text:

```
WEBVTT

00:00:01.752 --> 00:00:06.892
Well, this is going to be challenging, but we'll see how it goes.

00:00:06.892 --> 00:00:11.372
Okay. So we're at week three, and this is the last week of the top part.
```

- The header is the literal line `WEBVTT`, then a blank line before the first cue.
- One cue per segment, in order. The timing line is `HH:MM:SS.mmm --> HH:MM:SS.mmm`: the
  segment's `start` and `end` in hours, minutes, seconds, and milliseconds, taken from
  faster-whisper and rounded to the millisecond.
- The cue text is the segment's text on one line, trimmed of leading and trailing spaces;
  a segment left empty by that trim is dropped and produces no cue.
- Cues are separated by one blank line, and the file ends with one newline.
- A transcript with no speech is the `WEBVTT` header alone — a valid, empty cue list.

The file records only the spoken text and its timestamps, no metadata about how it was
made. It is the raw draft; the `transcript-pipeline` skill produces the readable final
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

## The viewer command

```
transcript-viewer <path> [--force] [--title TITLE]
```

Also runnable as a console script installed by `uv sync`.

| Argument | Default | Meaning |
|---|---|---|
| `<path>` | — | A media file, or a folder of recordings searched recursively. Required. |
| `--force` | off | Rebuild a viewer even when its `.html` already exists. |
| `--title` | — | The page heading. Defaults to the recording's or folder's name. |

It builds the viewer from the transcript beside each recording: `clip.clean.vtt` when it
exists (so the viewer shows the cleaned text and its headings), otherwise the raw
`clip.vtt`. A recording with neither prints a line saying so and is left for later.

- For a **single media file**, it writes `clip.html` beside it. A file with no transcript
  is an error (nothing to build).
- For a **folder**, it writes `clip.html` next to each recording that has a transcript, and
  one `index.html` at the folder's top level: the overview that searches across every
  recording in the folder. A recording's page is skipped when its `.html` already exists
  unless `--force`; the overview is rebuilt every run, so a newly added recording appears in
  it without `--force`. A folder with no transcripts is an error.

It reuses the transcription tool's media discovery, skip-by-existence, and same-stem
collision rules, and the same failure discipline: one plain line naming what is wrong,
never a traceback. A recording named `index` in a folder's top level is refused, because
its page and the overview would both be `index.html`.

### The HTML viewer

Each page is a single HTML file with its CSS and script inline and the transcript embedded
as inline JSON; it loads nothing over the network. It references its video only by a path
relative to the page (a bare filename for the per-recording page). So it opens straight
from disk on macOS, Windows, or Linux, and keeps working when the video and its `.html`
(and `.vtt`) are moved together to another folder. The embedded transcript text and the
video name are untrusted; the JSON escapes `<` so a `</script>` in the text cannot end the
data block, and the script writes that text to the page only as text, never as markup.

A **per-recording page** shows the player beside the transcript, and:

- A **line-by-line** view (one cue per row, with a timestamp) and a **full-text** view
  (cues flowed into paragraphs, broken at the larger gaps between cues), toggled by a
  button. In both, clicking any line or sentence seeks the player to that moment.
- Section **headings** shown in place, read from `NOTE heading:` markers in the transcript,
  and the document title from a `NOTE title:` marker.
- **Play-follow**: the cue playing now is highlighted. The transcript scrolls to keep it
  centered until you scroll the transcript yourself, which decouples the two so you can read
  ahead or behind; a **Jump to playing** button lights up, and clicking it re-couples them
  and centers the playing cue. Clicking a line also re-couples from that line. The same button
  appears in the toolbar, in the player row, and across the foot of the transcript, all kept in
  sync, so it is in reach wherever you have scrolled.
- A **search box** that highlights matches in the transcript and jumps to them.
- A timestamp that is also a real link to the video at that time, so a modifier-click or
  right-click opens just the video there in a new tab.

A **folder overview page** (`index.html`) has one shared player and a search box over every
recording's transcript. A match shows the recording, the time, and the surrounding text;
clicking it plays that recording at that moment in the shared player. Each recording also
links to its own per-recording page.

Both pages share these player and reading controls:

- **Playback speed** buttons under the video (1×, 1.25×, 1.5×, 1.75×, 2×); the keys `1`–`5`
  pick the same five rates.
- **Play/pause** with the space bar, and **seek** back or forward 5 seconds with the Left and
  Right arrow keys — from anywhere on the page, not only the focused video.
- **Fullscreen** the video with the `f` key (as well as the player's own control).
- **Picture-in-picture**: a button left of the speed buttons, and the `m` or `p` key, open the
  video in a floating window. Shown only where the browser supports it.
- A **draggable divider** between the transcript and the player; dragging it resizes both,
  and the video resizes with its side. The divider is hidden on a narrow, single-column
  window where the two stack instead.
- **Text zoom**: ctrl (or trackpad pinch) and the mouse wheel, anywhere on the page, scale
  the transcript text, like zooming a PDF, leaving the video unchanged.

The page ignores the keyboard shortcuts while you type in the search box. These controls hold
no state across a reload.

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
│       └── transcript-pipeline/
│           └── SKILL.md      # the pipeline + cleanup skill (see "The pipeline skill")
├── workspace/               # where recordings are processed; git-ignored, kept by .gitkeep
│   └── .gitkeep
├── src/
│   └── video_to_transcript/
│       ├── __init__.py       # __version__, read from package metadata
│       ├── __main__.py       # enables `python -m video_to_transcript`
│       ├── cli.py            # transcription CLI: arguments, per-file orchestration, messages
│       ├── viewer_cli.py     # viewer CLI: builds the HTML pages, messages
│       ├── discovery.py      # find the media under a path; same-stem collisions
│       ├── transcribe.py     # faster-whisper call → Transcript
│       ├── transcript.py     # Segment, Transcript, Heading, VttDocument data shapes
│       ├── output.py         # WebVTT read and write, and every output name
│       ├── viewer.py         # render a transcript into the HTML viewer
│       └── errors.py         # TranscriptError, the one user-facing failure type
└── tests/
    ├── test_output.py        # WebVTT rendering and the output file
    ├── test_vtt.py           # WebVTT reading, path names, the viewer write
    ├── test_viewer.py        # HTML viewer rendering and escaping
    ├── test_viewer_cli.py    # viewer CLI: pages, overview, skip, force, errors
    ├── test_discovery.py     # media discovery, stem collisions, skip logic
    ├── test_transcribe.py    # segment cleaning (trim and drop empty)
    └── test_cli.py           # CLI orchestration: transcribe, skip, force, errors
```

Keep the layers separate:

- `transcribe.py` knows faster-whisper and nothing about files.
- `output.py` knows the WebVTT format (read and write) and every output name, and nothing
  about faster-whisper.
- `viewer.py` knows the viewer's HTML; it takes parsed cues and returns a string, and knows
  nothing of files.
- `discovery.py` finds the media under a path; it knows the filesystem and imports no other
  layer, only the shared `errors` type.
- `transcript.py` holds the `Segment`, `Transcript`, `Heading`, and `VttDocument` shapes;
  it imports no other part, and the parts that produce or consume those values depend on it.
- `cli.py` and `viewer_cli.py` are the two entry points; each joins the parts and owns every
  message its user sees. Nothing imports a CLI.

## Safety

Media files are untrusted input, and so is the text of a `.vtt` the viewer reads and the
name of a media file. Three rules follow:

- Never build a shell command from a filename. Call faster-whisper and PyAV through their
  Python APIs, and if a subprocess is ever needed, pass arguments as a list, never
  `shell=True`.
- Decoding is PyAV's job. The tool does not parse container internals itself.
- The viewer treats transcript text and video names as data, never markup: the inline JSON
  escapes `<` so a `</script>` cannot end the data block, and the page's script writes that
  text to the DOM only as text.

## The pipeline skill

`.claude/skills/transcript-pipeline/SKILL.md` defines a Claude skill that drives the whole
flow over the `workspace/` folder: it works out which stage each recording is at and does
only what is left. It transcribes a recording that has no transcript (asking first whether
to install the model in the session or to hand the user the command to run on their own
machine), then does the cleaning, then builds the viewers.

The cleaning is the skill's own judgment step. It reads a recording's `.vtt` and writes two
files: `clip.clean.vtt`, the same cues with the text corrected and the title and section
headings carried as `NOTE title:` and `NOTE heading:` markers (so the viewer can show
them), and `clip.md`, a readable document — misheard words corrected from context;
punctuation, paragraphs, and line breaks restored; topic headings added; and filler
removed, while keeping what the speaker actually said. A coding agent that can delegate may
clean many files in parallel with smaller models, but need not. The skill's own file is its
contract; this section only places it in the pipeline.
