# lecture-pipeline

Turn a lecture recording into a clean transcript, distilled notes, and an interactive
viewer, all on your own machine. Transcription runs locally with
[faster-whisper](https://github.com/SYSTRAN/faster-whisper), so nothing leaves your computer.
The first run downloads a speech model (a few hundred MB); after that it works offline.

## How it works

```mermaid
flowchart TD
    rec([🎞️ recording<br/>clip.mp4 / clip.mp3]):::input
    own([📄 your own transcript<br/>clip.vtt · optional]):::input
    deck([📊 slide deck<br/>clip.pdf · optional]):::input

    transcribe["lecture-transcribe"]:::cli
    cleanup["transcript-pipeline<br/>correct · punctuate · add headings"]:::ai
    distill["distill-lecture + lecture-slides"]:::ai
    viewer["lecture-viewer"]:::cli

    vtt[clip.vtt<br/>raw transcript]:::file
    clean[clip.clean.vtt + clip.md<br/>corrected transcript]:::file
    digest([📝 clip.digest.md<br/>distilled notes]):::out
    pdf([📕 clip.annotated.pdf<br/>slides + notes]):::out
    html([🌐 clip.html + index.html<br/>interactive viewer]):::out

    rec --> transcribe --> vtt
    own -.->|optional| vtt
    vtt --> cleanup --> clean
    vtt -.->|skip cleanup| viewer
    clean --> viewer --> html
    clean --> distill
    deck --> distill
    distill --> digest
    distill --> pdf

    classDef input fill:#eef2ff,stroke:#6366f1,color:#312e81;
    classDef cli fill:#dbeafe,stroke:#2563eb,color:#1e3a8a;
    classDef ai fill:#fef3c7,stroke:#d97706,color:#78350f;
    classDef file fill:#f8fafc,stroke:#94a3b8,color:#334155;
    classDef out fill:#dcfce7,stroke:#16a34a,color:#14532d;
```

You start with a recording, plus a transcript if you already have one. If you don't,
`lecture-transcribe` creates it from the audio for you. A Claude skill, `transcript-pipeline`,
then cleans that transcript up: it fixes misheard words, restores punctuation and paragraphs,
and adds headings.

From the cleaned transcript, `lecture-viewer` builds an interactive page where you can search
the whole transcript, click any line to jump to that moment in the video, and change the
playback speed.

If the lecture has a slide deck, the `distill-lecture` skill condenses what the lecturer
actually said into two things: a Markdown digest of the key points, and a PDF of the original
slides with the most important points added on a notes page after each slide.

In the diagram, the amber steps are the Claude skills that do the judgment work; the blue
steps are command-line tools.

## Requirements

- A Mac (Apple Silicon) or Linux machine. No GPU needed; it runs on the CPU.
- Python 3.10 to 3.13. [uv](https://docs.astral.sh/uv/) is the simplest way to get both Python
  and the dependencies; plain pip works too (see Install).
- Network access **the first time only**, to download the speech model.

You do **not** need to install `ffmpeg`; it comes bundled.

## Install

The simplest path is [uv](https://docs.astral.sh/uv/): it installs the exact tested versions
and a matching Python for you. Install uv if you don't have it:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then, from this folder:

```bash
uv sync
```

That's it. `uv sync` reads `pyproject.toml` and the committed `uv.lock` and sets everything up.

### Without uv

It's a standard Python package, so pip works too. In a virtual environment:

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install .
```

That installs the dependencies and the `lecture-transcribe`, `lecture-viewer`, and
`lecture-slides` commands. uv is still recommended, because it pins the exact versions from
`uv.lock`, while pip resolves the latest within the ranges in `pyproject.toml`.

## Use it

Transcribe one file:

```bash
uv run lecture-transcribe talk.mp3
```

Transcribe every video and audio file in a folder (searched recursively):

```bash
uv run lecture-transcribe ~/Downloads/lecture-recordings
```

While a file transcribes, a progress bar shows how far along it is. Before the first file,
a short notice says the model is loading; the first run also downloads it.

### Common options

```bash
# The recording is in German (default is English; the tool does not auto-detect):
uv run lecture-transcribe interview.m4a --language de

# Use a larger, more accurate (and slower) model:
uv run lecture-transcribe talk.mp3 --model medium

# Redo files that were already transcribed:
uv run lecture-transcribe ~/recordings --force
```

| Option | Default | What it does |
|---|---|---|
| `--language` | `en` | The spoken language, as a code like `en`, `de`, `fr`, `es`. No auto-detection. |
| `--model` | `small` | Which model to use: `tiny`, `base`, `small`, `medium`, `large-v3`. Bigger is more accurate and slower. |
| `--force` | off | Transcribe again even if output already exists. |

A file that already has its `.vtt` is skipped, so you can safely re-run on a folder and
only new recordings are processed.

**Supported files.** Video: `.mp4 .mov .mkv .avi .webm .m4v`; audio: `.mp3 .m4a .wav
.flac .aac .ogg .opus .wma`. A single file you name directly is transcribed whatever its
extension.

## Clean it up and build a viewer

The raw `.vtt` is a faithful but rough transcript. This repo includes a Claude skill,
**`transcript-pipeline`**, that runs the remaining steps for a recording. It works out which
stage each file is at and does what is left. It transcribes a file that has none (asking
first whether to install the model here or give you the command for your own machine), and
corrects the transcript (misheard words fixed from context, punctuation and paragraphs
restored, headings and sub-headings added) into `clip.clean.vtt` and a readable `clip.md`,
then builds the viewer. Where a recording has a slide deck beside it (`clip.pdf`), it also
**distills the lecture**: a dense `clip.digest.md` you can read instead of watching, and
`clip.annotated.pdf`, the slides with a notes page of what the lecturer said after each one.
When a collection is finished it tidies the raw inputs (the uncleaned `.vtt` and the slide
PDF) into a `raw/` subfolder. Drop recordings into the `workspace/` folder and ask it to
process them.

The viewer is also a command you can run directly:

```bash
uv run lecture-viewer talk.mp4               # one recording → talk.html
uv run lecture-viewer ~/recordings/mycourse  # a folder → a page each + a searchable index.html
```

Each `clip.html` is a single self-contained file: a video player beside the transcript, with
a line-by-line and a full-text view, search, and click-any-line-to-jump. It opens straight
from disk on macOS, Windows, or Linux (it's just an HTML file), and keeps working when you
move the video and its `.html` together to another folder. A folder also gets an `index.html`
that searches across every recording in it.

Keyboard and controls:

- **Playback speed** `1`–`5`; **play/pause** space; **seek** ±5 s with the arrow keys.
- **Fullscreen** `f`; **picture-in-picture** `m` / `p` (where the browser supports it).
- **Search** `Cmd+K` / `Ctrl+K` to focus; matches highlight and jump to the moment.
- **Jump to playing** re-centres the transcript after you've scrolled away.
- A draggable divider between the panes, and ctrl-wheel text zoom. Press `?` for the full list.

The keys work anywhere on the page except while you type in the search box. Each page and
overview entry is titled `<filename>: <subject>`.

## Troubleshooting

- **`Warning: You are sending unauthenticated requests to the HF Hub...`** This is harmless.
  The model download works without an account; it's just a little slower. To silence it and
  get faster downloads, make a free token at <https://huggingface.co/settings/tokens> and set
  `HF_TOKEN=hf_... ` before the command.
- **It seems stuck on the first run.** It's downloading the model (a few hundred MB). This
  happens once; later runs start instantly and work offline.
- **A file fails.** The tool prints a `failed` line for that file and keeps going with the
  rest. A corrupt or unsupported recording won't stop the whole batch.

## More detail

`SPEC.md` is the full specification: every flag, the exact WebVTT format, and the rules
the tool follows. `uv run pytest` runs the test suite.

## Built with

Every dependency is installed from [PyPI](https://pypi.org/) and pinned in `uv.lock`. All are
open source under a permissive license:

| Library | Role | License |
|---|---|---|
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Speech-to-text | MIT |
| [CTranslate2](https://github.com/OpenNMT/CTranslate2) | Runs the Whisper model on the CPU | MIT |
| [PyAV](https://github.com/PyAV-Org/PyAV) | Decodes audio from media files | BSD-3-Clause |
| [tqdm](https://github.com/tqdm/tqdm) | Progress bar | MPL-2.0 / MIT |
| [pypdf](https://github.com/py-pdf/pypdf) | Reads slide-deck text, merges the annotated PDF | BSD-3-Clause |
| [reportlab](https://www.reportlab.com/) | Renders the annotated-deck notes pages | BSD-3-Clause |

The speech models are OpenAI's [Whisper](https://github.com/openai/whisper) models (MIT),
downloaded on first run.

There is no separate `ffmpeg` install because PyAV's PyPI wheels bundle the FFmpeg libraries
(LGPL). This project does not contain or redistribute FFmpeg itself; it arrives through
PyAV when you run `uv sync`.

## License

[MIT](LICENSE) © 2026 Mischa Orlow. Use, modify, and redistribute it freely; keep the
copyright and licence notice.
