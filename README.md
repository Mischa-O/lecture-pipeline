# video-to-transcript

Turn a video or audio recording into a transcript, on your own machine. Point the tool at
one file or a whole folder; for each recording it writes two files next to the original:

- **`clip.json`** — every spoken segment with its start and end time, plus the text.
- **`clip.md`** — just the text, in paragraphs, ready to read or edit.

Transcription runs locally with [faster-whisper](https://github.com/SYSTRAN/faster-whisper).
Nothing is uploaded to a cloud service. The first run downloads a speech model (a few
hundred MB); after that it works offline.

## Requirements

- A Mac (Apple Silicon) or Linux machine. No GPU needed — it runs on the CPU.
- [uv](https://docs.astral.sh/uv/), which manages Python and the dependencies for you.
- Network access **the first time only**, to download the speech model.

You do **not** need to install `ffmpeg` — it comes bundled.

## Install

Install uv if you don't have it:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then, from this folder, create the environment:

```bash
uv sync
```

That's it. `uv sync` reads the locked dependency list and sets everything up.

## Use it

Transcribe one file:

```bash
uv run video-to-transcript talk.mp3
```

Transcribe every video and audio file in a folder (searched recursively):

```bash
uv run video-to-transcript ~/Downloads/lecture-recordings
```

While a file transcribes, a progress bar shows how far along it is. Before the first file,
a short notice says the model is loading; the first run also downloads it.

### Common options

```bash
# The recording is in German (default is English — the tool does not auto-detect):
uv run video-to-transcript interview.m4a --language de

# Use a larger, more accurate (and slower) model:
uv run video-to-transcript talk.mp3 --model medium

# Redo files that were already transcribed:
uv run video-to-transcript ~/recordings --force
```

| Option | Default | What it does |
|---|---|---|
| `--language` | `en` | The spoken language, as a code like `en`, `de`, `fr`, `es`. No auto-detection. |
| `--model` | `small` | Which model to use: `tiny`, `base`, `small`, `medium`, `large-v3`. Bigger = more accurate and slower. |
| `--force` | off | Transcribe again even if output already exists. |

A file that already has both its `.json` and `.md` is skipped, so you can safely re-run on
a folder and only new recordings are processed.

**Supported files** — video: `.mp4 .mov .mkv .avi .webm .m4v`; audio: `.mp3 .m4a .wav
.flac .aac .ogg .opus .wma`. A single file you name directly is transcribed whatever its
extension.

## Clean it up (optional second step)

The `.md` is a faithful but raw transcript. This repo also includes a Claude skill,
**`transcript-cleanup`**, that reads a transcript and produces a polished version: misheard
words fixed from context, punctuation and paragraphs restored, and headings added. It
writes `clip.clean.md`. See `.claude/skills/transcript-cleanup/`.

## Troubleshooting

- **`Warning: You are sending unauthenticated requests to the HF Hub...`** — harmless. The
  model download works without an account; it's just a little slower. To silence it and get
  faster downloads, make a free token at <https://huggingface.co/settings/tokens> and set
  `HF_TOKEN=hf_... ` before the command.
- **It seems stuck on the first run** — it's downloading the model (a few hundred MB). This
  happens once; later runs are instant to start and work offline.
- **A file fails** — the tool prints a `failed` line for that file and keeps going with the
  rest. A corrupt or unsupported recording won't stop the whole batch.

## More detail

`SPEC.md` is the full specification — every flag, the exact JSON shape, and the rules the
tool follows. `uv run pytest` runs the test suite.
