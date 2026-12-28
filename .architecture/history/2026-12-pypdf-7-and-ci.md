# 2026-12 — pypdf cap raised to <8 (verified) and GitHub Actions CI added; contract v9 → v10

**Who:** Claude Code, directed by Mischa-O.
**Date:** 2026-12-28 (UTC).
**Change:** accept the grouped Dependabot bump (PR #3) after verification, and add the repo's
first CI. `pyproject.toml` raises `pypdf>=6,<7` → `>=6,<8`; `uv.lock` moves `pypdf` 6.21.4 → 7.4.2,
`tqdm` 4.70.1 → 4.70.2, `pytest` 9.1.1 → 9.2.0 (the other caps unchanged). A `.github/workflows/ci.yml`
runs `uv sync --locked` + `uv run pytest` across Python 3.10–3.13 and a slide/viewer smoke job. This
bumps the contract v9 → v10 because it edits a binding rule (`keep-av-and-faster-whisper-pinned`, the
pypdf cap). No Python signature changed.

**Why the pypdf major bump was accepted.** The rule pins `pypdf` to its current major on purpose,
so a 6→7 bump is not auto-mergeable on green. pypdf 7.4.2 was verified against the only part that
imports it (`slides.py`): `lecture-slides text` still extracts per-slide text from the bundled deck,
and `lecture-slides annotate` still merges a notes page after each slide (6-slide deck + 6 notes →
12 pages) with the output readable by pypdf 7. The full suite passes (146) on 7.4.2. Only then was
the cap raised to `<8`.

**Why CI now.** The repo had no mechanized gate, so Dependabot PRs had no check to merge on. CI runs
the suite across the whole supported Python range (Node is present on the runner, so the viewer's
node-checked JS tests run rather than skip), and a smoke job exercises the real pypdf/reportlab path
(`text` + `annotate` on the example deck) and the viewer build — the layers the unit tests do not
cover, and exactly where a pypdf major bump could break silently.

**Lessons.**

- **A grouped dependency PR that touches `pyproject.toml` is not lock-only.** PR #3 looked like a
  routine group bump but raised a deliberate major cap; triage must read the `pyproject.toml` diff,
  not just `uv.lock`. Lock-only bumps within existing ranges stay auto-mergeable once CI is green; a
  raised cap on `av`/`faster-whisper`/`pypdf`/`reportlab`/`requires-python` must be re-verified
  against this rule first.

- **→ rule `keep-av-and-faster-whisper-pinned` (updated).** The pypdf clause now reads `>=6,<8`
  (majors 6 and 7), records that 7.x was checked against `slides.py`'s `text` and `annotate`, and
  keeps the instruction not to cross to a new major without that check.

**Touches:** interface `command-line interface` / dependencies, rule `keep-av-and-faster-whisper-pinned`
(updated), `pyproject.toml`, `uv.lock`, `.github/workflows/ci.yml` (new), `ARCHITECTURE.md`.
