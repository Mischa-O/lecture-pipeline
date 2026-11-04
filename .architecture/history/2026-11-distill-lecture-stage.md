# 2026-11 — The distill-a-lecture stage; contract v6 → v7

**Who:** Claude Code, directed by Mischa-O.
**Date:** 2026-11-04 (UTC).
**Change (uncommitted):** a new distill stage turns a lecture deck + cleaned transcript into
dense notes in two forms. It adds two package parts (`slides`, `slides_cli`), a third console
script (`transcript-slides`), two deps (`pypdf`, `reportlab`), a WebVTT `NOTE para` marker, and
viewer touches. Bumps v6 → v7: new parts/interfaces and edits to rules `one-way-dependencies`,
`only-entry-points-print`, `atomic-output-write`, `keep-av-and-faster-whisper-pinned`,
`one-global-keydown-listener`.

## New parts

- **slides** (`slides.py`) — reads a deck's per-slide text (`read_slide_texts`, `slide_count`)
  and writes the annotated deck (`write_annotated_pdf`): every original slide kept, a reportlab
  notes page inserted after a slide that has notes. The only module importing `pypdf`/`reportlab`
  (both lazy), the way `transcribe` alone imports faster-whisper. Raises `TranscriptError`,
  never prints. Imports only `output` + `errors` (+ the two libs).
- **slides_cli** (`slides_cli.py`) — the `transcript-slides` entry point, two subcommands:
  `text` dumps per-slide text as JSON on stdout (the repo's first structured-data stdout
  interface, for the `distill-lecture` skill to parse); `annotate` writes `<stem>.annotated.pdf`
  from a JSON notes file, skip-if-exists unless `--force`.

## Decisions / dead ends

- **Two-tier lazy-import guard** in `slides`, mirroring `transcribe`: `ModuleNotFoundError` →
  install hint (`uv sync`); broader `ImportError` → "failed to load" (installed but broken).
- **pypdf resolves pages lazily.** A guard wrapping only `PdfReader(path)` does NOT catch an
  encrypted/corrupt deck — it raises on first `.pages` access. `_open_pdf` forces the page tree
  with `len(reader.pages)` inside the guard, so a parse/decryption error fails as one plain line
  there, not as a traceback escaping later. (Dead end: likely retried — the constructor looks
  like the read.)
- **Annotated PDF = reportlab notes page inserted after each slide via pypdf merge**, chosen
  over rendering slide images with PyMuPDF: PyMuPDF is AGPL, and insertion keeps the original
  slide pages unchanged (copied, not re-rendered).
- **Two presentations, by design:** `clip.digest.md` is a delivery-order narrative (not
  per-slide); `clip.annotated.pdf` is per-slide. Not a duplication to collapse.
- **`slides_cli.main` carries the deliberate untrusted-input `except Exception` → one line**,
  the same net `cli`/`viewer_cli` carry — an untrusted PDF/notes file makes pypdf/reportlab
  raise any type. Ruff now reports THREE intentional BLE001, not two.
- **`slides` refuses a symlinked deck on read** (`_open_pdf`), honoring
  `no-escape-the-named-directory` as `read_vtt` does.

## Changed ownership / interfaces

- **output** now also owns `annotated_pdf_path` and `write_bytes_atomically` (binary atomic
  write). `write_text_atomically` and `write_bytes_atomically` share one `_atomic_write(path,
  write_callable)` — same temp-sibling + `os.replace` + symlink refusal. `.annotated.pdf` is a
  skip-trusted output, so it goes through the atomic path like `.vtt`/`.html`.
- **transcript**: `VttDocument` gained `paragraph_starts: tuple[float, ...] = ()`.
- **WebVTT clean format** gained a valueless `NOTE para` marker (read by `read_vtt` into
  `paragraph_starts`; the viewer opens a full-text paragraph on such a cue via a `p` flag in
  `_video_cues`). Behavioral contract in `SPEC.md`.
- **Dependencies:** `pypdf>=6,<7`, `reportlab>=5,<6` (pure-Python wheels, pinned to current
  major like faster-whisper, isolated to `slides`); `uv.lock` regenerated.

## Viewer touches (no Python signature change beyond the above)

- **Keydown (rule `one-global-keydown-listener`, updated):** the one `document` listener gained
  `?` (toggle shortcuts popover), `Escape` (close it), and `Cmd/Ctrl+K` (focus search). `Cmd/
  Ctrl+K` is the one deliberate modifier shortcut, handled BEFORE the meta/ctrl/alt yield — the
  single exception to that guard. The WCAG 2.1.4 single-key tradeoff now covers `?` too.
- **PiP icon** is now an inline SVG built with `createElementNS` from trusted constants. Rule
  `viewer-neutralizes-untrusted-input` still holds: new DOM/attribute sinks take only numbers or
  trusted constants; `el()`'s attribute whitelist widened to `aria-*`/`title`/`role` for trusted
  values only.
- **Titles:** page and overview-entry titles are composed as `"<stem>: <NOTE-title>"` in
  `viewer_cli._display_title`; the viewer still renders the title verbatim.

## Skill layer (not package code)

- `transcript-pipeline` now also drives `distill-lecture` (default on; opt-out phrase "only the
  HTML with the cleaned transcript") and tidies raw inputs (uncleaned `.vtt` + raw `.pdf`) into a
  `raw/` subfolder. The new `distill-lecture` skill owns the distill judgment.
- **Video/audio are deliberately NOT moved into `raw/`** (user's call): the viewer plays the
  video by its sibling filename, so moving it would break every page. Only the uncleaned `.vtt`
  and raw `.pdf` move. The raw-move is a skill step, not package code.

## Notes-page rendering reworked (2026-11-04 follow-up, user feedback)

Structural contract unchanged — originals still copied verbatim (`writer.add_page(source_page)`),
so v7 stays accurate, no version bump. Only the inserted notes pages changed.

- **Notes pages take the deck's slide size** (uniform across all notes pages), via `_page_size(page)`:
  reads the **crop box** (what a viewer displays), falling back to the media box, and swaps width/
  height when `page.rotation % 360 in (90, 270)`. pypdf returns `/Rotate` unnormalized, so `% 360`
  is required — a plain `in (90, 270)` misses -90/450. (Caught bug.)
- **Note renders as bullet points**, one per non-empty line (`_note_bullets`, replacing the old
  `_note_blocks` paragraph/bullet split). It strips a leading `-`/`*`/`•` only when a space follows
  it (or it is the whole line), so content like "-5 degrees" keeps its sign — an unconditional strip
  was lossy and was caught in review.
- **Each bullet is a reportlab `Paragraph`** with a `•` `bulletText` in the body font, NOT a
  `ListFlowable`: a ListFlowable draws its bullet glyph in Helvetica, so the page would show two
  typefaces instead of one.
- **Font is Bitstream Vera Sans** (reportlab-bundled `Vera.ttf`/`VeraBd.ttf`), registered and embedded
  once via `@functools.cache _notes_font()` — the package's first process-wide font-registration cache,
  chosen over a hand-rolled module global per the stdlib idiom; Helvetica fallback if the files are
  missing. Fixed sizes are module constants `_NOTES_BODY_PT`/`_NOTES_HEADER_PT`/`_NOTES_MARGIN_PT`
  — the package's first Python-side typography tunables.
- **`_render_notes_page` wraps `document.build`** and translates a reportlab LayoutError into a
  `TranscriptError`: a slide too small to fit the header — newly reachable once notes take the slide
  size — must fail as one plain line (naming the slide and its size), not a traceback.
- **Testing note:** reportlab always declares an unused Helvetica canvas default in page resources,
  so a test asserts the Vera font is embedded/used, not the absence of Helvetica.

**Touches:** part `slides`, part `slides_cli`, part `output`, part `transcript`, part `viewer`,
interface `slides_cli → slides`, interface `slides_cli → output`, interface `slides → output`,
interface `command-line interface`, rule `one-way-dependencies`, rule `only-entry-points-print`,
rule `atomic-output-write`, rule `keep-av-and-faster-whisper-pinned`, rule
`one-global-keydown-listener`, rule `viewer-neutralizes-untrusted-input` (still holds), rule
`no-escape-the-named-directory` (still holds), `src/video_to_transcript/slides.py`,
`src/video_to_transcript/slides_cli.py`, `src/video_to_transcript/output.py`,
`src/video_to_transcript/transcript.py`, `src/video_to_transcript/viewer.py`,
`src/video_to_transcript/viewer_cli.py`, `pyproject.toml`, `uv.lock`, `SPEC.md`.
