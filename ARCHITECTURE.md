# Architecture Contract — v3
> Binding. The enforce skill holds the code to every clause here. Changing a contract
> bumps its version, on purpose, with a History entry under `.architecture/history/`.
> History store: `.architecture/history/`. Dates are UTC; today is 2026-10-11.

`video-to-transcript` is a local command-line tool. It transcribes one media file or a
directory of them with faster-whisper and writes one file beside each input: a `.vtt`
(WebVTT) of segment timestamps and text. A separate Claude skill, `transcript-cleanup`,
is the optional second stage. `SPEC.md` is the behavioral contract (CLI, WebVTT format);
this file is the structural one.

## Parts

- **cli** (`src/video_to_transcript/cli.py`) — parses arguments, discovers the media,
  runs the model once over all of it, and prints one line per file. The only part that
  reads arguments and the only part that writes to stdout or stderr.
- **transcribe** (`src/video_to_transcript/transcribe.py`) — turns a media path into a
  `Transcript` through faster-whisper. The only part that imports `faster_whisper`.
- **output** (`src/video_to_transcript/output.py`) — owns the WebVTT output format and its
  path. Knows WebVTT; knows nothing of faster-whisper.
- **transcript** (`src/video_to_transcript/transcript.py`) — the frozen data types
  `Segment` and `Transcript`. `Transcript` carries `language`, `model`,
  `duration_seconds`, and `segments`; only `segments` is read downstream, the rest are the
  transcription's own properties. Depends on no other part.
- **errors** (`src/video_to_transcript/errors.py`) — the one user-facing exception type
  `TranscriptError` and the `one_line` helper that flattens a cause to a single line.

## Interfaces

### cli → transcribe · v2 · function
`cli` reaches faster-whisper only through:
- `supported_languages() -> frozenset[str]` — the codes to validate `--language` against,
  before any model load. Raises `TranscriptError` if faster-whisper is missing or its
  language table moved.
- `Transcriber(model_name: str, compute_type: str)` — loads one model. Raises
  `TranscriptError` on a load failure, naming both a bad model name and an offline
  first-run download as possible causes.
- `Transcriber.transcribe(path: Path, language: str, progress: ProgressCallback | None =
  None) -> Transcript` — one file. `ProgressCallback = Callable[[float, float], None]` is
  invoked after each decoded segment with `(seconds decoded, total audio seconds)`;
  `transcribe` never prints, so the display stays in `cli` (rule `only-cli-prints`).
  v1 → v2 (2026-10-11): the optional `progress` parameter was added.

### cli → output · v2 · function
`cli` writes results only through:
- `output_path(media: Path) -> Path` — the `.vtt` sibling.
- `write_transcript(transcript: Transcript, media: Path) -> None` — writes that one file.
- `is_done` reads existence through `output_path`; no other part forms the output name.
- v1 → v2 (2026-10-11): the output became a single `.vtt`, so `output_paths -> (.json,
  .md)` became `output_path -> .vtt`.

### transcribe → transcript · v1 · function · and output → transcript · v1 · function
Both parts use `Segment` and `Transcript` as plain frozen values. `transcript` imports
neither, so the dependency arrows point one way (rule `one-way-dependencies`).

### command-line interface · v2 · cli · contract: `SPEC.md` (binding)
The console script `video-to-transcript <path> [--language --model --force
--compute-type]` and its WebVTT output format are defined in `SPEC.md`. That file is the
contract; do not restate its field list or flag semantics here.
- v1 → v2 (2026-10-11): the output format became WebVTT, replacing the JSON+Markdown pair.

## Rules

- **one-way-dependencies** *(error)* — dependencies point one way: `transcript` imports no
  other part; `errors` imports no other part; `cli` imports `transcribe`, `output`, and
  `errors`, and nothing imports `cli`. No cycles. _Check: grep intra-package imports._
- **asr-only-in-transcribe** *(error)* — only `transcribe` imports `faster_whisper` or
  `av`. Another part reaching the ASR backend directly breaks the layer that exists to
  contain it. _Check: grep `faster_whisper`/`import av` outside `transcribe.py`._
  _History: 2026-10-transcript-source-leak._
- **only-cli-prints** *(error)* — only `cli` writes to stdout or stderr; every other part
  signals a user-facing failure by raising `TranscriptError`, which `cli` alone prints,
  and reports progress through the `ProgressCallback` `cli` supplies, never by printing.
  _Check: grep `print(`/`sys.stdout`/`sys.stderr`/`tqdm` outside `cli.py`._
- **progress-only-when-interactive** *(warn)* — the transcription progress bar (tqdm) is
  written to stderr only when stderr is a terminal (`sys.stderr.isatty()`); a redirected
  or piped run writes no bar, so progress never appears in captured output or a transcript
  file. The per-file `transcribing`/`done` lines print either way. _Check: reader judgment
  of `_transcription_progress`._ _History: 2026-10-progress-reporting._
- **progress-degrades-never-crashes** *(error)* — the progress/display path degrades on a
  bad value; it never crashes. When the audio duration is unusable (0, negative, or
  non-finite), the bar drops to tqdm's default indeterminate form instead of a custom
  `bar_format` that would format a `None` total. A failure while displaying progress is
  never routed through the per-file media-failure `except` in `_run`, which would misreport
  a good transcription as a failed file and leak the internal message. _Check: reader
  judgment of `_transcription_progress`._ _History: 2026-10-progress-bar-none-total-crash._
- **error-before-use** *(error)* — before the tool uses a prerequisite (the faster-whisper
  install, the input path), it asserts it is present and fails with one plain line naming
  what is missing and the fix — never a raw traceback. _Check: reader judgment._
- **clean-user-facing-errors** *(error)* — no internals (exception class, stack frame,
  module name) leak into a user string except through `one_line`, which flattens a cause
  the message deliberately includes. _Check: reader judgment of user strings._
- **no-system-ffmpeg-check** *(error)* — never add a check for a system `ffmpeg` binary.
  PyAV bundles the ffmpeg libraries; such a check would reject a working machine.
  _Check: grep for an `ffmpeg` binary probe._
- **atomic-output-write** *(error)* — `write_transcript` writes the `.vtt` through a temp
  sibling and an atomic `os.replace`, and refuses a symlinked output path first, so a failed
  or interrupted write never leaves a truncated file that `is_done` would later skip as
  complete. _Check: reader judgment._
  _History: 2026-10-non-atomic-pair-write, 2026-10-json-to-vtt-output._
- **no-escape-the-named-directory** *(error)* — discovery does not follow directory
  symlinks (`os.walk(followlinks=False)`), and `write_transcript` refuses to write through
  a symlinked output path, so the tool never reads or writes outside the directory the
  user named. _Check: reader judgment._ _History: 2026-10-symlink-traversal._
- **keep-av-and-faster-whisper-pinned** *(error)* — do not loosen the `av>=11,<14.3` or
  `faster-whisper>=1.0,<2` caps, or `requires-python <3.14`, without re-checking that
  faster-whisper still calls `av.open(metadata_errors=...)`, still exposes
  `tokenizer._LANGUAGE_CODES`, and that `av` still ships wheels for the Python range.
  _Check: reader judgment of the `pyproject.toml` diff._
  _History: 2026-10-pyav-metadata-errors-pin._

## Intent

The code has converged to `SPEC.md`; there is no unbuilt architecture to build toward.
The split between the tool and the cleanup skill is deliberate and recorded so it is not
mistaken for missing work:

- **cleanup stays a skill, not tool code** *(scope, intentional)* — the second stage
  that corrects words and adds headings is the `transcript-cleanup` Claude skill
  (`.claude/skills/transcript-cleanup/`), which reads the `.vtt` and writes `clip.clean.vtt`
  and `clip.md`. It is delivered, and it
  lives outside the Python package on purpose: the tool produces a faithful transcript,
  and the judgment-heavy cleanup is a separate step. **Delta:** none to build; do not fold
  cleanup into the tool.

Explicitly out of scope (SPEC): word-level timestamps, speaker diarization, cloud
transcription, translation, model-download hardening, duration caps.
