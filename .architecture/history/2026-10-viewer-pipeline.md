# 2026-10 — A viewer stage was built; the tool grew a second entry point

**Who:** Claude Code, directed by Mischa-O.
**Tried:** the contract's Intent said the code had converged to `SPEC.md` and there was no
unbuilt architecture — the tool transcribed, and the `transcript-cleanup` skill was the only
later stage.
**Believed:** the pipeline ended at a cleaned transcript; anything past it was out of scope.
**Realized:** a third stage was worth building — a self-contained HTML viewer (player plus
searchable transcript) per recording, and one `index.html` overview per folder, built over a
git-ignored `workspace/` folder. Building it added three parts and a second console script,
and it reshaped three rules and the Intent. The skill was renamed `transcript-cleanup` →
`transcript-pipeline`: it now detects each file's stage and does only what is left
(transcribe if needed, clean, build viewers), and its cleaning writes time-anchored
`NOTE title:` / `NOTE heading:` markers into `clip.clean.vtt` that `read_vtt` reads back as
the document title and section headings.

**Lesson → three new parts, three interfaces, three reshaped rules, the Intent.**

New parts:
- **discovery** (`discovery.py`) holds `find_media`, `first_stem_collision`,
  `MEDIA_EXTENSIONS`, and `media_under(path)` — the shared "path exists, walk it, has media"
  opening both entry points use. It was extracted from `cli` so the viewer command need not
  import `cli` (nothing imports an entry point). It imports only `errors`; it is a helper the
  entry points share, not a new layer, so `one-way-dependencies` still holds.
- **viewer** (`viewer.py`) is pure: `render_video_page` / `render_collection_page` return a
  self-contained HTML string, with CSS and script inline and the transcript embedded as
  inline JSON. It imports only `transcript`. No I/O, no printing. Its security and
  correctness dead ends are recorded separately (`2026-10-file-url-viewer-hazards`).
- **viewer_cli** (`viewer_cli.py`) is the `transcript-viewer` console script (a second
  `[project.scripts]` entry). It builds a `<stem>.html` per recording and one `index.html`
  overview per folder; skip-if-exists unless `--force`; the overview is rebuilt every run so a
  new recording appears without `--force`.

`output` was extended, not split: it now also **reads** WebVTT (`read_vtt(path) ->
VttDocument`), owns the new sibling names (`clean_vtt_path`, `viewer_path`,
`transcript_source`), and writes any output through a generalized `write_text_atomically`.
It still owns every output name; the `cli → output` clause "no other part forms the output
name" now extends to `.html` and `.clean.vtt`. `transcript` gained the frozen `Heading` and
`VttDocument` values.

Reshaped rules:
- **`only-cli-prints` → `only-entry-points-print`**: there are now two entry points (`cli`,
  `viewer_cli`); every other part still raises `TranscriptError` or returns a value. Both
  entry points carry the same deliberate untrusted-input `except Exception` (ruff BLE001
  reports both; intentional, and they match).
- **`no-escape-the-named-directory` now covers reads**: `read_vtt` refuses a symlinked source
  the same way a write refuses a symlinked destination. A review found the read side was
  following symlinks out of the named tree.
- **`atomic-output-write` now covers the viewer**: `.html` is skip-trusted, so `write_viewer`
  writes through `write_text_atomically` (temp sibling, `os.replace`, refuse symlink). Same
  truncated-output-skipped-as-done hazard the retired JSON+MD pair created.

Intent: the "no unbuilt architecture" and "cleanup stays a skill, nothing past it" claims are
superseded by this entry — the viewer stage is built and the skill is `transcript-pipeline`.

**Touches:** part `discovery` (new), part `viewer` (new), part `viewer_cli` (new), part
`output`, part `transcript`, interface `cli → discovery` (new), interface `viewer_cli →
discovery/output/viewer` (new), interface `output → transcript`, rule `only-cli-prints` →
`only-entry-points-print`, rule `no-escape-the-named-directory`, rule `atomic-output-write`,
the Intent, the `transcript-pipeline` skill, `pyproject.toml`, `SPEC.md`.
