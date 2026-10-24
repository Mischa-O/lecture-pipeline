# Architecture Contract — v6
> Binding. The enforce skill holds the code to every clause here. Changing a contract
> bumps its version, on purpose, with a History entry under `.architecture/history/`.
> History store: `.architecture/history/`. Dates are UTC; today is 2026-10-24.

`video-to-transcript` is a local command-line tool. It transcribes one media file or a
directory of them with faster-whisper and writes one file beside each input: a `.vtt`
(WebVTT) of segment timestamps and text. A second console script, `transcript-viewer`,
builds a self-contained HTML viewer (player plus searchable transcript) from a transcript.
A Claude skill, `transcript-pipeline`, drives the later stages: it corrects a transcript and
builds the viewers. `SPEC.md` is the behavioral contract (CLI, WebVTT format); this file is
the structural one.

## Parts

- **cli** (`src/video_to_transcript/cli.py`) — the `video-to-transcript` entry point: parses
  arguments, discovers the media through `discovery`, runs the model once over all of it, and
  prints one line per file. One of two entry points that read arguments and write to stdout
  or stderr.
- **viewer_cli** (`src/video_to_transcript/viewer_cli.py`) — the `transcript-viewer` entry
  point: parses arguments, discovers the media through `discovery`, reads each transcript
  through `output`, renders it through `viewer`, and prints one line per file. Builds a
  `<stem>.html` per recording and one `index.html` overview per folder; skip-if-exists unless
  `--force`; the overview is rebuilt every run.
- **transcribe** (`src/video_to_transcript/transcribe.py`) — turns a media path into a
  `Transcript` through faster-whisper. The only part that imports `faster_whisper`.
- **viewer** (`src/video_to_transcript/viewer.py`) — pure render of a `VttDocument` into a
  self-contained HTML viewer string (CSS and script inline, transcript as inline JSON). No
  I/O, no printing; imports only `transcript`.
- **discovery** (`src/video_to_transcript/discovery.py`) — finds the media under a path and
  spots output-name collisions (`find_media`, `media_under`, `first_stem_collision`,
  `MEDIA_EXTENSIONS`). The shared opening both entry points use. Knows the filesystem; prints
  nothing; imports only `errors`. A helper the entry points share, not a layer.
- **output** (`src/video_to_transcript/output.py`) — owns the WebVTT format (read and write)
  and every output name beside a media file (`.vtt`, `.clean.vtt`, `.html`). Knows WebVTT;
  knows nothing of faster-whisper.
- **transcript** (`src/video_to_transcript/transcript.py`) — the frozen data types
  `Segment`, `Transcript`, `Heading`, and `VttDocument`. `Transcript` carries `language`,
  `model`, `duration_seconds`, and `segments`; only `segments` is read downstream, the rest
  are the transcription's own properties. `VttDocument` (cues, headings, title) is what
  `read_vtt` returns and `viewer` renders. Depends on no other part.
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
  `transcribe` never prints, so the display stays in `cli` (rule `only-entry-points-print`).
  v1 → v2 (2026-10-11): the optional `progress` parameter was added.

### cli → output · v2 · function
`cli` writes results only through:
- `output_path(media: Path) -> Path` — the `.vtt` sibling.
- `write_transcript(transcript: Transcript, media: Path) -> None` — writes that one file.
- `is_done` reads existence through `output_path`; no other part forms the output name, a
  clause that now extends to `.clean.vtt` and `.html`.
- v1 → v2 (2026-10-11): the output became a single `.vtt`, so `output_paths -> (.json,
  .md)` became `output_path -> .vtt`.

### cli → discovery · v1 · function · and viewer_cli → discovery · v1 · function
Both entry points find the media only through `discovery`:
- `media_under(path: Path) -> list[Path]` — the path exists and holds media, or a
  `TranscriptError`. The shared opening both commands run before their own work.
- `find_media(path: Path) -> list[Path]` and `first_stem_collision(paths) -> tuple | None`.
`discovery` imports only `errors`; nothing imports an entry point, which is why the shared
walk lives here rather than in `cli` (History: 2026-10-viewer-pipeline).

### viewer_cli → output · v1 · function · and viewer_cli → viewer · v1 · function
`viewer_cli` reads and renders only through these:
- `transcript_source(media) -> Path | None` — the `.clean.vtt`, else the `.vtt`, else None.
- `read_vtt(path) -> VttDocument` — parse a transcript; refuses a symlinked source.
- `viewer_path(media) -> Path` and `write_viewer(html, path) -> None` — the `.html` name and
  its atomic write.
- `render_video_page(document, video_name, title) -> str` and
  `render_collection_page(entries, title) -> str` — the HTML strings.

### transcribe → transcript · v1 · function · and output → transcript · v2 · function
`transcribe` and `output` use `Segment` and `Transcript` as plain frozen values; `output`
also uses `Heading` and `VttDocument` (produced by `read_vtt`, consumed by `viewer`).
`transcript` imports no other part, so the dependency arrows point one way (rule
`one-way-dependencies`).
- output → transcript v1 → v2 (2026-10-11): `Heading` and `VttDocument` were added for the
  read side.

### command-line interface · v3 · cli, viewer_cli · contract: `SPEC.md` (binding)
Two console scripts, `video-to-transcript <path> [--language --model --force
--compute-type]` and `transcript-viewer <path> [--force --title]`, and the WebVTT output
format are defined in `SPEC.md`. That file is the contract; do not restate its field list or
flag semantics here.
- v1 → v2 (2026-10-11): the output format became WebVTT, replacing the JSON+Markdown pair.
- v2 → v3 (2026-10-11): the `transcript-viewer` console script was added.

## Rules

- **one-way-dependencies** *(error)* — dependencies point one way: `transcript` imports no
  other part; `errors` imports no other part; `discovery` imports only `errors`; `viewer`
  imports only `transcript`. The entry points sit on top: `cli` imports `transcribe`,
  `output`, `discovery`, and `errors`; `viewer_cli` imports `discovery`, `output`, `viewer`,
  `transcript`, and `errors`. Nothing imports an entry point (`cli`, `viewer_cli`), which is
  why their shared walk lives in `discovery`. No cycles. _Check: grep intra-package imports._
  _History: 2026-10-viewer-pipeline._
- **asr-only-in-transcribe** *(error)* — only `transcribe` imports `faster_whisper` or
  `av`. Another part reaching the ASR backend directly breaks the layer that exists to
  contain it. _Check: grep `faster_whisper`/`import av` outside `transcribe.py`._
  _History: 2026-10-transcript-source-leak._
- **only-entry-points-print** *(error)* — only the two entry points (`cli`, `viewer_cli`)
  write to stdout or stderr; every other part signals a user-facing failure by raising
  `TranscriptError`, which an entry point alone prints, and reports progress through the
  `ProgressCallback` `cli` supplies, never by printing. Each entry point carries one
  deliberate untrusted-input `except Exception` (ruff BLE001 reports both; intentional).
  _Check: grep `print(`/`sys.stdout`/`sys.stderr`/`tqdm` outside `cli.py` and `viewer_cli.py`._
  _History: 2026-10-viewer-pipeline._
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
- **atomic-output-write** *(error)* — every skip-trusted output (`.vtt` from
  `write_transcript`, `.html` from `write_viewer`) is written through `write_text_atomically`:
  a temp sibling and an atomic `os.replace`, refusing a symlinked path first, so a failed or
  interrupted write never leaves a truncated file a later run would skip as complete.
  _Check: reader judgment._
  _History: 2026-10-non-atomic-pair-write, 2026-10-json-to-vtt-output, 2026-10-viewer-pipeline._
- **no-escape-the-named-directory** *(error)* — `discovery` does not follow directory
  symlinks (`os.walk(followlinks=False)`), and `output` refuses a symlinked path on both
  sides: `write_text_atomically` on a write and `read_vtt` on a read, so the tool never reads
  or writes outside the directory the user named. _Check: reader judgment._
  _History: 2026-10-symlink-traversal, 2026-10-viewer-pipeline._
- **keep-av-and-faster-whisper-pinned** *(error)* — do not loosen the `av>=11,<14.3` or
  `faster-whisper>=1.0,<2` caps, or `requires-python <3.14`, without re-checking that
  faster-whisper still calls `av.open(metadata_errors=...)`, still exposes
  `tokenizer._LANGUAGE_CODES`, and that `av` still ships wheels for the Python range.
  _Check: reader judgment of the `pyproject.toml` diff._
  _History: 2026-10-pyav-metadata-errors-pin._
- **viewer-neutralizes-untrusted-input** *(error)* — the viewer renders an untrusted
  transcript and an untrusted video filename into a page a browser runs from `file://`, with
  no server and no runtime fetch, so it closes both injection vectors at render time and
  tolerates a hostile `.vtt`: the inlined transcript JSON escapes `<` to `<`; untrusted
  text reaches the DOM only through `textContent`, never HTML; every video and page reference
  goes through `_relative_url` (a `./` prefix plus per-segment `quote`), never `encodeURI`,
  so a `javascript:`/`data:`/`//host` filename cannot become a runnable link; `read_vtt`
  rejects a non-finite timestamp that would serialize to unparseable JSON and blank the page.
  _Check: reader judgment of `viewer.py` and `read_vtt`._
  _History: 2026-10-file-url-viewer-hazards._
- **splitter-constants-match-css-grid** *(warn)* — the CSS owns the viewer's default
  two-pane layout (`#app` `grid-template-columns: minmax(320px,1fr) 8px minmax(400px,1.3fr)`).
  The splitter's JS constants `LEFT_MIN=320`, `RIGHT_MIN=400`, `SPLITTER_PX=8` MUST equal
  those CSS numbers; they are tied only by a comment. `clampLeft` clamps a drag with them.
  The JS sets an inline `grid-template-columns` override only while dragging and clears it
  with `removeProperty` to restore the CSS default. Editing the CSS grid without updating the
  JS constants silently makes the drag clamp disagree with the rendered columns. _Check: reader
  judgment that the three JS constants match the CSS minmaxes in `viewer.py`._
  _History: 2026-10-viewer-interactive-controls._
- **one-global-keydown-listener** *(warn)* — page-global keyboard shortcuts live in one
  `document` `keydown` listener inside `buildPlayer`, guarded in order: yield to a focused
  `INPUT`/`TEXTAREA`, then yield on any meta/ctrl/alt modifier; add a new shortcut there, never
  as a second global listener (the search box's own element-level listener is not the global
  one). The single-key shortcuts — `f`, space, `ArrowLeft`/`ArrowRight`, `m`/`p`, and digits
  `1`–`5` — are intentionally global and not focus-gated behind an opt-in or remappable (a
  deliberate WCAG 2.1.4 (Character Key Shortcuts) tradeoff the user chose for the whole set,
  mitigated by the typing/modifier guard), so do not "fix" them into focus-gating. Two
  additional yields are by design, not accidents to remove: space and the arrows also yield
  when the `<video>` itself is focused (it drives those natively and identically) and, on the
  overview before a recording is loaded (`!videoEl.src`), so the results list still scrolls;
  `m`/`p` fire only where `pipOk` holds (same gate as the PiP button, rule
  `capability-gated-control-rendering`). _Check: grep `addEventListener("keydown"` in
  `viewer.py`; the `document`-level one is unique, and its single-key set matches this list._
  _History: 2026-10-viewer-interactive-controls, 2026-10-viewer-more-controls._
- **capability-gated-control-rendering** *(warn)* — a viewer control the browser may not
  support is rendered only behind a feature-detection gate, and its keyboard shortcut shares
  that same gate so the key never acts where the button is absent. The first such control is
  the PiP button and its `m`/`p` keys, both gated on `pipOk` (standard
  `document.pictureInPictureEnabled`, else Safari's `webkitSupportsPresentationMode`); the
  action itself uses the standard API with a `webkitSetPresentationMode` fallback. Add a
  may-be-unsupported control this way: one detection flag, button and shortcut both read it.
  _Check: reader judgment that the gated button and its key read the same detection flag._
  _History: 2026-10-viewer-more-controls._
- **mirror-a-control-through-shared-state** *(warn)* — one logical control shown in several
  DOM places is the same control, not copies: build the elements into one array and drive them
  from one state and one click handler, so they stay synced and a new mount site is one array
  push. The "Jump to playing" control is the pattern — three buttons (toolbar, player row via
  `player.controls`, full-width transcript foot `.jump-bottom`) in the `jumps` array, one
  follow state toggled across all by `follow(on)`, all re-coupling on click. Do not add a
  second copy with its own state. _Check: reader judgment that a multi-site control holds one
  state and one handler, not per-site duplicates._ _History: 2026-10-viewer-more-controls._

## Intent

The code has converged to `SPEC.md`; there is no unbuilt architecture to build toward.
The split between the deterministic tool and the judgment-heavy skill is deliberate and
recorded so it is not mistaken for missing work:

- **correction and viewing stay in a skill, not tool code** *(scope, intentional)* — the
  later stages are the `transcript-pipeline` Claude skill
  (`.claude/skills/transcript-pipeline/`), renamed from `transcript-cleanup`
  (History: 2026-10-viewer-pipeline). It detects each file's stage and does only what is
  left: it corrects the transcript (writing `clip.clean.vtt` with time-anchored
  `NOTE title:`/`NOTE heading:` markers, plus a readable `clip.md`) and builds the viewers.
  The judgment-heavy work lives outside the Python package on purpose; the two console
  scripts stay deterministic. **Delta:** none to build; do not fold correction into the tool.
- **the viewer is built** *(scope, delivered)* — the `transcript-viewer` script and the
  `discovery`/`viewer`/`viewer_cli` parts are delivered; the viewer stage that the earlier
  Intent said did not exist is now the third stage of the pipeline.

Explicitly out of scope (SPEC): word-level timestamps, speaker diarization, cloud
transcription, translation, model-download hardening, duration caps.
