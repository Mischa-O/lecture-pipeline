# lecture-pipeline

Turn a lecture recording into a clean transcript, distilled notes, and an interactive viewer.

[Install](#install) · [Use it](#use-it) · [The viewer](#the-viewer) · [Built with](#built-with)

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

Download your lecture videos. If you don't have transcriptions,
`lecture-transcribe` can create them on your own computer. 

The `transcript-pipeline` skill cleans the
transcript: fixing misheard words, restoring punctuation and paragraphs, and adding headings.

`lecture-viewer` builds an interactive page you can search, click to jump, and play at any
speed. If the lecture has slides.

The `distill-lecture` condenses what the lecturer said into a
Markdown digest and a PDF with the key points after each slide.

## Features

| Name | Type | What it does |
|---|---|---|
| `lecture-transcribe` | tool | Locally transcribe a recording or a whole folder to a timestamped WebVTT transcript. |
| `lecture-viewer` | tool | Build the interactive HTML viewer (player plus searchable transcript) and a course-wide searchable index. |
| `lecture-slides` | tool | Annotate a slide deck with a notes page after each slide. |
| `transcript-pipeline` | skill | Clean the raw transcript (fix misheard words, restore punctuation and paragraphs, add headings) and drive the whole flow. |
| `distill-lecture` | skill | Condense a lecture and its slides into a Markdown digest and an annotated PDF. |

## Requirements
- Python 3.10 to 3.13. [uv](https://docs.astral.sh/uv/) is the simplest way to get Python and
  the dependencies; pip works too.

## Install

```bash
uv sync
```

### Without uv

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install .
```

This installs the dependencies and all three commands: `lecture-transcribe`,
`lecture-viewer`, and `lecture-slides`.

## Use it

1. **Add your recordings.** Put your lecture recording(s), and transcripts if you already
   have them, into `./workspace/<course-name>/`.

2. **Ask Claude to run the pipeline.** Point the `transcript-pipeline` skill at the folder.
   It works out each file's stage and does the rest: it transcribes what has no transcript,
   corrects it (misheard words, punctuation, paragraphs, headings) into `clip.clean.vtt` and
   a readable `clip.md`, and builds the viewer. For a recording with a slide deck (`clip.pdf`)
   it also runs `distill-lecture`, writing a dense `clip.digest.md` and `clip.annotated.pdf`
   (the slides with a notes page after each one).

3. **Or run the tools yourself.** These commands do the mechanical steps without Claude. They
   skip the transcript cleaning, which is the skill's judgment step.

   Transcribe a recording or a whole folder to a timestamped WebVTT transcript:

   ```bash
   uv run lecture-transcribe workspace/LLMs101/Lecture01.mp4   # one file
   uv run lecture-transcribe workspace/LLMs101                 # the whole course folder
   ```

   The first run downloads the transcription model and takes a while. Files that already have
   a transcript are skipped, so re-running a folder processes only new recordings.

   | Option | Default | What it does |
   |---|---|---|
   | `--language` | `en` | Spoken language, as a code (`en`, `de`, `fr`, `es`). No auto-detection. |
   | `--model` | `small` | Model: `tiny`, `base`, `small`, `medium`, `large-v3`. Bigger is more accurate and slower. |
   | `--force` | off | Transcribe again even if output exists. |

   Video formats: `.mp4 .mov .mkv .avi .webm .m4v`; audio: `.mp3 .m4a .wav .flac .aac .ogg
   .opus .wma`.

   Build the viewer, one page per recording plus a searchable `index.html` for the folder:

   ```bash
   uv run lecture-viewer workspace/LLMs101/Lecture01.mp4   # one recording → Lecture01.html
   uv run lecture-viewer workspace/LLMs101                 # a page each + a searchable index.html
   ```

   The third command, `lecture-slides`, annotates a deck from per-slide notes, but those notes
   come from `distill-lecture`, so it runs as part of step 2 rather than on its own.

## The viewer

Each `clip.html` is self-contained: a player beside the transcript, with line-by-line and
full-text views, search, and click-to-jump. It opens straight from disk on macOS, Windows, or
Linux, and keeps working when you move the video and its `.html` together. A folder also gets
an `index.html` that searches across every recording.

Controls:

- **Speed** `1`–`5`; **play/pause** space; **seek** ±5 s with the arrow keys.
- **Fullscreen** `f`; **picture-in-picture** `m` / `p` (where the browser supports it).
- **Search** `Cmd+K` / `Ctrl+K` to focus; matches highlight and jump.
- **Jump to playing** re-centres the transcript after you scroll away.
- A draggable divider between the panes, and ctrl-wheel text zoom. Press `?` for the full list.

Shortcuts work everywhere except the search box. Pages are titled `<filename>: <subject>`.

## Troubleshooting

- **`Warning: ... unauthenticated requests to the HF Hub ...`** Harmless. For faster, quiet
  downloads, set an `HF_TOKEN` from <https://huggingface.co/settings/tokens>.
- **Stuck on the first run?** It's downloading the model (a few hundred MB), once. Later runs
  start instantly.
- **A file fails?** It prints a `failed` line and moves on; one bad file won't stop the batch.

## Built with

All dependencies come from [PyPI](https://pypi.org/), pinned in `uv.lock`, each under a
permissive license:

| Library | Role | License |
|---|---|---|
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Speech-to-text | MIT |
| [CTranslate2](https://github.com/OpenNMT/CTranslate2) | Runs the Whisper model on the CPU | MIT |
| [PyAV](https://github.com/PyAV-Org/PyAV) | Decodes audio from media files | BSD-3-Clause |
| [tqdm](https://github.com/tqdm/tqdm) | Progress bar | MPL-2.0 / MIT |
| [pypdf](https://github.com/py-pdf/pypdf) | Reads slide-deck text, merges the annotated PDF | BSD-3-Clause |
| [reportlab](https://www.reportlab.com/) | Renders the annotated-deck notes pages | BSD-3-Clause |

Speech models: OpenAI [Whisper](https://github.com/openai/whisper) (MIT), downloaded on first
run. No separate `ffmpeg`: PyAV's wheels bundle the FFmpeg libraries (LGPL), so this repo does
not ship or redistribute FFmpeg itself.

## License

[MIT](LICENSE) © 2026 Mischa Orlow.
