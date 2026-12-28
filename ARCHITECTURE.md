# Architecture Contract — v11
> Binding. The enforce skill holds the code to every clause here. Changing a contract
> bumps its version, on purpose, with a History entry under `.architecture/history/`.
> History store: `.architecture/history/`. Dates are UTC; today is 2026-12-28.

`lecture-pipeline` is a local command-line toolkit. Its first console script,
`lecture-transcribe`, transcribes one media file or a directory of them with faster-whisper
and writes one file beside each input: a `.vtt` (WebVTT) of segment timestamps and text. A
second console script, `lecture-viewer`,
builds a self-contained HTML viewer (player plus searchable transcript) from a transcript. A
third, `lecture-slides`, reads a lecture deck's per-slide text and writes the deck annotated
with notes. Two Claude skills drive the later stages: `transcript-pipeline` corrects a
transcript and builds the viewers; `distill-lecture` turns a deck + cleaned transcript into
dense notes. `SPEC.md` is the behavioral contract (CLI, WebVTT format); this file is the
structural one.

## Parts

- **cli** (`src/lecture_pipeline/cli.py`) — the `lecture-transcribe` entry point: parses
  arguments, discovers the media through `discovery`, runs the model once over all of it, and
  prints one line per file. One of three entry points that read arguments and write to stdout
  or stderr.
- **viewer_cli** (`src/lecture_pipeline/viewer_cli.py`) — the `lecture-viewer` entry
  point: parses arguments, discovers the media through `discovery`, reads each transcript
  through `output`, renders it through `viewer`, and prints one line per file. Builds a
  `<stem>.html` per recording and one `index.html` overview per folder; skip-if-exists unless
  `--force`; the overview is rebuilt every run.
- **slides_cli** (`src/lecture_pipeline/slides_cli.py`) — the `lecture-slides` entry
  point: subcommand `text` prints a deck's per-slide text as JSON on stdout (structured-data
  interface for the `distill-lecture` skill), `annotate` writes `<stem>.annotated.pdf` from a
  JSON notes file (skip-if-exists unless `--force`). The third entry point that reads arguments
  and writes stdout/stderr.
- **transcribe** (`src/lecture_pipeline/transcribe.py`) — turns a media path into a
  `Transcript` through faster-whisper. The only part that imports `faster_whisper`.
- **slides** (`src/lecture_pipeline/slides.py`) — reads a deck's per-slide text and writes
  the annotated deck (original slides + a reportlab notes page after each slide that has notes).
  The only part that imports `pypdf`/`reportlab` (both lazy). No printing; imports only `output`
  and `errors`.
- **viewer** (`src/lecture_pipeline/viewer.py`) — pure render of a `VttDocument` into a
  self-contained HTML viewer string (CSS and script inline, transcript as inline JSON). No
  I/O, no printing; imports only `transcript`.
- **discovery** (`src/lecture_pipeline/discovery.py`) — finds the media under a path and
  spots output-name collisions (`find_media`, `media_under`, `first_stem_collision`,
  `MEDIA_EXTENSIONS`). The shared opening both entry points use. Knows the filesystem; prints
  nothing; imports only `errors`. A helper the entry points share, not a layer.
- **output** (`src/lecture_pipeline/output.py`) — owns the WebVTT format (read and write)
  and every output name beside a media file (`.vtt`, `.clean.vtt`, `.html`, `.annotated.pdf`),
  plus the atomic writers (`write_text_atomically`, `write_bytes_atomically`, both over one
  `_atomic_write`). Knows WebVTT; knows nothing of faster-whisper.
- **transcript** (`src/lecture_pipeline/transcript.py`) — the frozen data types
  `Segment`, `Transcript`, `Heading`, and `VttDocument`. `Transcript` carries `language`,
  `model`, `duration_seconds`, and `segments`; only `segments` is read downstream, the rest
  are the transcription's own properties. `VttDocument` (cues, headings, title,
  `paragraph_starts`) is what `read_vtt` returns and `viewer` renders. Depends on no other part.
- **errors** (`src/lecture_pipeline/errors.py`) — the one user-facing exception type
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

### slides_cli → slides · v1 · function · and slides_cli → output · v1 · function
`slides_cli` does the slide-deck work only through these:
- `read_slide_texts(pdf) -> list[str]` — each slide's text in order; raises `TranscriptError`.
- `slide_count(pdf) -> int` — the page count; raises `TranscriptError`.
- `write_annotated_pdf(pdf, notes, out=None) -> Path` — the annotated deck; `notes` is one
  string per slide; raises `TranscriptError` on a count mismatch or an unreadable deck.
- `annotated_pdf_path(pdf) -> Path` (from `output`) — the `.annotated.pdf` sibling name.

### slides → output · v1 · function
`slides` forms its output name and writes only through `output`:
- `annotated_pdf_path(slides_pdf) -> Path` and `write_bytes_atomically(path, data) -> None`.
No other part forms the `.annotated.pdf` name or writes the bytes (rule `atomic-output-write`).

### command-line interface · v5 · cli, viewer_cli, slides_cli · contract: `SPEC.md` (binding)
Three console scripts, `lecture-transcribe <path> [--language --model --force
--compute-type]`, `lecture-viewer <path> [--force --title]`, and `lecture-slides
{text|annotate} <pdf> …`, and the WebVTT output format are defined in `SPEC.md`. That file is
the contract; do not restate its field list or flag semantics here.
- v1 → v2 (2026-10-11): the output format became WebVTT, replacing the JSON+Markdown pair.
- v2 → v3 (2026-10-11): the `lecture-viewer` console script was added.
- v3 → v4 (2026-11-04): the `lecture-slides` console script was added.
- v4 → v5 (2026-12-13): the project was renamed to `lecture-pipeline`; the three console
  scripts became `lecture-transcribe`, `lecture-viewer`, `lecture-slides` (was
  `video-to-transcript`, `transcript-viewer`, `transcript-slides`) and the package became
  `lecture_pipeline`. Names only; no behavior, flag, or output changed.

## Rules

- **one-way-dependencies** *(error)* — dependencies point one way: `transcript` imports no
  other part; `errors` imports no other part; `discovery` imports only `errors`; `viewer`
  imports only `transcript`; `slides` imports only `output` and `errors` (plus pypdf/reportlab).
  The entry points sit on top: `cli` imports `transcribe`, `output`, `discovery`, and `errors`;
  `viewer_cli` imports `discovery`, `output`, `viewer`, `transcript`, and `errors`; `slides_cli`
  imports `slides`, `output`, and `errors`. Nothing imports an entry point (`cli`, `viewer_cli`,
  `slides_cli`). No cycles. _Check: grep intra-package imports._
  _History: 2026-10-viewer-pipeline, 2026-11-distill-lecture-stage._
- **asr-only-in-transcribe** *(error)* — only `transcribe` imports `faster_whisper` or
  `av`. Another part reaching the ASR backend directly breaks the layer that exists to
  contain it. _Check: grep `faster_whisper`/`import av` outside `transcribe.py`._
  _History: 2026-10-transcript-source-leak._
- **only-entry-points-print** *(error)* — only the three entry points (`cli`, `viewer_cli`,
  `slides_cli`) write to stdout or stderr; every other part (`slides` included) signals a
  user-facing failure by raising `TranscriptError`, which an entry point alone prints, and
  reports progress through the `ProgressCallback` `cli` supplies, never by printing. Each entry
  point carries one deliberate untrusted-input `except Exception` (ruff BLE001 reports all
  three; intentional). _Check: grep `print(`/`sys.stdout`/`sys.stderr`/`tqdm` outside `cli.py`,
  `viewer_cli.py`, and `slides_cli.py`; confirm `slides.py` prints nothing._
  _History: 2026-10-viewer-pipeline, 2026-11-distill-lecture-stage._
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
  `write_transcript`, `.html` from `write_viewer`, `.annotated.pdf` from `write_annotated_pdf`)
  is written through an atomic writer — `write_text_atomically` for text, `write_bytes_atomically`
  for the PDF, both over one `_atomic_write(path, write_callable)`: a temp sibling and an atomic
  `os.replace`, refusing a symlinked path first, so a failed or interrupted write never leaves a
  truncated file a later run would skip as complete. _Check: reader judgment._
  _History: 2026-10-non-atomic-pair-write, 2026-10-viewer-pipeline, 2026-11-distill-lecture-stage._
- **no-escape-the-named-directory** *(error)* — `discovery` does not follow directory
  symlinks (`os.walk(followlinks=False)`); `output`'s `_atomic_write` refuses a symlinked path
  on every write and `read_vtt` refuses one on a read; `slides._open_pdf` refuses a symlinked
  deck on read, so the tool never reads or writes outside the directory the user named.
  _Check: reader judgment._
  _History: 2026-10-symlink-traversal, 2026-10-viewer-pipeline, 2026-11-distill-lecture-stage._
- **keep-av-and-faster-whisper-pinned** *(error)* — do not loosen the `av>=11,<14.3` or
  `faster-whisper>=1.0,<2` caps, or `requires-python <3.14`, without re-checking that
  faster-whisper still calls `av.open(metadata_errors=...)`, still exposes
  `tokenizer._LANGUAGE_CODES`, and that `av` still ships wheels for the Python range. (As of
  2026-12 the newest `av` is 19.1.0, which ships only `cp312-abi3` wheels — none for 3.10 or
  3.11 — so raising the cap past 14.x would force `requires-python` up to `>=3.12`; the cap holds
  until dropping 3.10/3.11 is a deliberate choice. `faster-whisper` 1.2.1 is already the latest
  and only requires `av>=11`, so our cap, not its dependency, is what holds `av` back.) `pypdf>=6,<8`
  (majors 6 and 7; 7.x was verified against `slides.py`'s per-slide `text` read and the `annotate`
  page merge before the cap was raised from `<7`) and `reportlab>=5,<6` are likewise pinned and
  isolated to `slides` (no other part imports them); do not raise the `pypdf` cap to a new major
  without re-checking those two `slides.py` uses. _Check: reader judgment of the `pyproject.toml`
  diff._ _History: 2026-10-pyav-metadata-errors-pin, 2026-11-distill-lecture-stage, 2026-12-pypdf-7-and-ci, 2026-12-dependency-refresh._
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
  `INPUT`/`TEXTAREA`; handle `Cmd/Ctrl+K` (focus the search box) — the one deliberate modifier
  shortcut, taken before the next guard; then yield on any meta/ctrl/alt modifier; add a new
  shortcut there, never as a second global listener (the search box's own element-level listener
  is not the global one). The single-key shortcuts — `f`, space, `ArrowLeft`/`ArrowRight`,
  `m`/`p`, digits `1`–`5`, `j` (jump to playing), `?` (toggle the shortcuts popover), and
  `Escape` (close it) — are intentionally global and not focus-gated behind an opt-in or remappable (a
  deliberate WCAG 2.1.4 (Character Key Shortcuts) tradeoff the user chose for the whole set,
  mitigated by the typing/modifier guard), so do not "fix" them into focus-gating. Two
  additional yields are by design, not accidents to remove: space and the arrows also yield
  when the `<video>` itself is focused (it drives those natively and identically) and, on the
  overview before a recording is loaded (`!videoEl.src`), so the results list still scrolls;
  `m`/`p` fire only where `pipOk` holds (same gate as the PiP button, rule
  `capability-gated-control-rendering`); `j` fires only where the page registered
  `keyHooks.jump` (the recording page), so it stays typeable on the overview, which has no
  playing cue to jump to. The recording page's match stepping (`Enter`/`Shift+Enter`) is on the
  search box's own element listener, not this global one. _Check: grep `addEventListener("keydown"`
  in `viewer.py`; the `document`-level one is unique, and its single-key set matches this list._
  _History: 2026-10-viewer-interactive-controls, 2026-10-viewer-more-controls, 2026-11-distill-lecture-stage, 2026-12-viewer-search-cursor-resume._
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
- **viewer-position-persists-best-effort** *(warn)* — the recording page is the one viewer that
  keeps state across a reload: the playback position, in `localStorage`. Every access
  (`savePos`/`loadPos`/`clearPos`) is wrapped in `try/catch` and degrades to "not remembered",
  because storage may be absent, full, or disabled (Safari private mode, or a `file://` page
  where the browser blocks it). The key carries `location.pathname` (`"lecture-pos:" +
  location.pathname + "|" + data.video`) because every `file://` page shares one opaque storage
  origin, so two recordings opened from disk must not collide; the untrusted `data.video` is only
  ever a key, never a DOM sink. A position is remembered only while it is worth resuming — past
  `MIN_RESUME_S` and not at the finished end (`rememberPos` guards the `pagehide`/
  `visibilitychange` saves, and `ended` clears it), so opening-and-closing without playing cannot
  overwrite the saved position and a finished recording reopens at the start. A `#t=` deep-link wins
  over a saved position. _Check: reader judgment that every `localStorage` access in `viewer.py`
  is guarded and the key includes `location.pathname`._ _History: 2026-12-viewer-search-cursor-resume._

## Intent

The code has converged to `SPEC.md`; there is no unbuilt architecture to build toward.
The split between the deterministic tool and the judgment-heavy skill is deliberate and
recorded so it is not mistaken for missing work:

- **correction and distilling stay in agent instructions, not tool code** *(scope, intentional)* —
  the later judgment stages are two procedure files, `.claude/skills/transcript-pipeline/`
  (cleaning, renamed from `transcript-cleanup`, History: 2026-10-viewer-pipeline) and
  `.claude/skills/distill-lecture/` (distilling). They are agent-neutral instructions: Claude Code
  loads them as skills, and any other agent or framework — on a local or remote model — reads them
  as plain instructions, surfaced by `AGENTS.md`, and symlinked under `.agents/skills/` so
Codex-style tools discover them as skills too (History: 2026-12-agent-agnostic-instructions). The
  cleaning procedure detects each file's stage and does only what is left: it corrects the transcript
  (writing `clip.clean.vtt` with time-anchored `NOTE` markers — the set is `SPEC.md`'s, not
  enumerated here — plus a readable `clip.md`), runs the distill procedure where a deck exists, and
  builds the viewers. The distill judgment (what the lecturer said, condensed) lives in the
  `distill-lecture` procedure; the deterministic slide-deck work it drives is the `slides`/`slides_cli`
  parts (`lecture-slides`). The judgment-heavy work lives outside the Python package on purpose; the
  three console scripts stay deterministic. **Delta:** none to build; do not fold correction or
  distilling into the tool, and do not add a model backend to the package — the agent and its model
  are the user's choice. _History: 2026-11-distill-lecture-stage, 2026-12-agent-agnostic-instructions._
- **the viewer is built** *(scope, delivered)* — the `lecture-viewer` script and the
  `discovery`/`viewer`/`viewer_cli` parts are delivered; the viewer stage that the earlier
  Intent said did not exist is now the third stage of the pipeline.

Explicitly out of scope (SPEC): word-level timestamps, speaker diarization, cloud
transcription, translation, model-download hardening, duration caps.
