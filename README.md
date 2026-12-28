# lecture-pipeline

Turn a lecture recording into a clean transcript, distilled notes, and an interactive viewer.

[Install](#install) · [Run the pipeline](#run-the-pipeline) · [Outputs](#outputs) · [Built with](#built-with)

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

Download your lecture recordings (and optionally transcriptions), and run the pipeline with Claude, Codex, or a local agent, or by yourself. **Make sure you have the appropriate rights to give the recordings and transcriptions to your AI agent.**

To see an example, clone the repo and open [`workspace/example-course/`](workspace/example-course/): a short Neuromatch Academy lecture taken all the way through (the clip, its slides, the cleaned transcript, distilled notes, and the viewer), reused under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See its [`CREDITS.md`](workspace/example-course/CREDITS.md).

## Features

| Name | Type | What it does |
|---|---|---|
| `transcript-pipeline` | skill | Run the whole pipeline or parts of it. Includes cleaning up the raw transcript. |
| `distill-lecture` | skill | Condense a lecture and its slides into a Markdown digest and an annotated PDF. |
| `lecture-transcribe` | tool | Locally transcribe a lecture recording. |
| `lecture-viewer` | tool | Build an interactive HTML viewer (player plus searchable transcript) and a course-wide searchable index. |
| `lecture-slides` | tool | Annotate a slide deck with a notes page after each slide. |

## Requirements
- `3.10 ≤ Python ≤ 3.13`. [uv](https://docs.astral.sh/uv/) is the simplest way to get Python
  and the dependencies; pip works too.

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

## Run the pipeline

1. **Add your recordings.** Put your lecture recording(s), and transcripts if you already
   have them, into `./workspace/<course-name>/`.

2. **Run the pipeline with an agent.** In Claude, run the `/transcript-pipeline` skill. With
   another agent or framework — on a local or remote model — point it at the repo and it
   follows [`AGENTS.md`](AGENTS.md) to drive the same steps. Either way, tell it which outputs
   you want; by default it makes them all.

3. **Or run the tools yourself.**

   **3.1** Transcribe a recording or a whole folder to a timestamped WebVTT transcript:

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

   **3.2** Build the viewer, one page per recording plus a searchable `index.html` for the folder:

   ```bash
   uv run lecture-viewer workspace/LLMs101/Lecture01.mp4   # one recording → Lecture01.html
   uv run lecture-viewer workspace/LLMs101                 # a page each + a searchable index.html
   ```

   The third command, `lecture-slides`, annotates a deck from per-slide notes, but those notes
   come from `distill-lecture`, so it runs as part of step 2 rather than on its own.

**Your responsibility.** You choose which AI drives the pipeline, so it is on you to have the
right to use it with your material: check that your chosen agent, service, or model is permitted
to process these particular recordings and transcripts — under both the AI provider's terms and
your own rights in the content. A hosted model receives everything you send it; a local one
keeps it on your machine.

## Outputs

Everything is written next to the recording, named after it:

| Output | What it is |
|---|---|
| `clip.vtt` | The raw transcript, with segment timestamps. |
| `clip.clean.vtt` + `clip.md` | The corrected transcript: a cleaned WebVTT, and a readable Markdown version. |
| `clip.digest.md` | Distilled notes, dense enough to read instead of watching. |
| `clip.annotated.pdf` | The slide deck with a notes page after each slide. |
| `clip.html` | The interactive viewer for one recording. |
| `index.html` | One searchable overview of a whole folder. |

When the `transcript-pipeline` skill finishes a folder, it tidies each recording's originals,
the raw `clip.vtt` and the slide deck `clip.pdf`, into a `raw/` subfolder, leaving the finished
files and the media (which the viewer plays by name) in place.

### The viewer

Each `clip.html` is self-contained: a player beside the transcript, with line-by-line and
full-text views, search, and click-to-jump. It opens straight from disk on macOS, Windows, or
Linux, and keeps working when you move the video and its `.html` together. A folder's
`index.html` searches across every recording.

Controls:

- **Speed** `1`–`5`; **play/pause** space; **seek** ±5 s with the arrow keys.
- **Fullscreen** `f`; **picture-in-picture** `m` / `p` (where the browser supports it).
- **Search** `Cmd+K` / `Ctrl+K` to focus; it ignores accents, punctuation, and small typos,
  shows the match count (`3 / 12`), and steps through matches with ‹ / › or Enter / Shift+Enter.
- **Jump to playing** `j` re-centers the transcript after you scroll away.
- **Resume** a recording where you left off, offered as a dismissable bar when you reopen it.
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
