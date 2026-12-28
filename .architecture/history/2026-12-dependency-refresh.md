# 2026-12 — Refresh dependencies to latest within caps; av blocked past 14 by Python wheels; contract v10 → v11

**Who:** Claude Code, directed by Mischa-O.
**Date:** 2026-12-28 (UTC).
**Change:** `uv lock --upgrade` to bring every dependency to its newest version allowed by the
existing caps — 23 packages moved, including `reportlab` 5.1.0 → 5.2.0, `ctranslate2` 4.8.2 →
4.9.5, `onnxruntime` 1.31.0 → 1.32.0, `huggingface-hub` 2.2.0 → 2.8.0, and `numpy` 2.5.4 → 2.5.5.
No cap and no pyproject entry changed; `uv.lock` is the only non-doc file touched. The contract
bumps v10 → v11 only because the `keep-av-and-faster-whisper-pinned` rule gained the av-wheel note
below.

**The "others" upgrade, resolved.** This closed out the plan to move `av`, `faster-whisper`, and
`reportlab` past their caps. The finding:

- **faster-whisper** 1.2.1 is already the newest release (no 2.x exists), so its `<2` cap has
  nothing to move to.
- **reportlab**'s newest is 5.2.0, inside the `<6` cap — a lock bump, not a cap change.
- **av** is the only cap-raise candidate (installed 14.2.0, newest 19.1.0), and it is blocked:
  faster-whisper only requires `av>=11`, so our `<14.3` cap is what holds it back, but `av` 19.1.0
  ships only `cp312-abi3` wheels — none for Python 3.10 or 3.11. Raising the cap would break
  install on 3.10/3.11 (the pinning rule's "ships wheels for the Python range" check), unless
  `requires-python` is first raised to `>=3.12` — a separate, deliberate choice to drop two Python
  versions, not a routine dependency bump. The cap stays at `<14.3`.

**How it is proven.** `uv sync --locked` succeeds, the full suite passes (152), and — because the
refresh moves the inference stack (`ctranslate2`, `onnxruntime`, `numpy`) that unit tests do not
exercise — a real transcription of the bundled example clip with the `tiny` model produced a valid
58-cue VTT. The new CI smoke job plus the matrix (3.10–3.13) guard the rest.

**Lesson → rule `keep-av-and-faster-whisper-pinned` (updated).** Recorded why `av` cannot move past
14.x today: abi3-cp312-only wheels on the newer majors, and that our cap (not faster-whisper's
`av>=11`) is the gate. A future reader who wants newer `av` now knows the real cost is dropping
Python 3.10/3.11, not a quick bump.

**Touches:** interface `command-line interface` / dependencies, rule
`keep-av-and-faster-whisper-pinned` (updated), `uv.lock`, `ARCHITECTURE.md`.
