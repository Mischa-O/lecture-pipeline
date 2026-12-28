# 2026-12 — Viewer search gained fuzzy matching, a match cursor, a `j` key, and resume; contract v8 → v9

**Who:** Claude Code, directed by Mischa-O.
**Date:** 2026-12-28 (UTC).
**Change:** `viewer.py`'s inlined `_JS`/`_CSS` grew four viewer features, with `SPEC.md`,
`README.md`, and `tests/test_viewer.py` updated. No Python interface signature changed — no new
part, no new interface. The contract bumps v8 → v9 because it edits a binding rule
(`one-global-keydown-listener`, adding `j`) and adds one (`viewer-position-persists-best-effort`).

What changed:

1. **One shared search matcher** replaces the old `toLowerCase().indexOf` substring scan on both
   pages (the recording page's `runSearch` and the overview's `showResults`), and the old `mark`
   highlighter becomes `markRanges`. The matcher is accent- and punctuation-insensitive (`fold`:
   lowercase, NFD, strip combining marks and apostrophes) and typo-tolerant with a length-gated
   optimal-string-alignment edit cap (`termTol`: 0 / 1 / 2 for ≤3 / ≤6 / ≥7 characters, transposition
   counted as one edit). A query matches when every term matches some whole word (AND, any order);
   `searchRanges` returns whole-word ranges into the ORIGINAL untrusted text, so `markRanges` renders
   them through `textContent` exactly as `mark` did. The matcher is pure logic and is proven in node
   (like `clampLeft`), not by string-presence.
2. **A match cursor** on the recording page: a `k / n` counter, wrapping ‹/› buttons, `Enter`/
   `Shift+Enter`, and a single `.current` highlight moved across both views by `setCurrent` —
   independent of the play-follow `.active`/`activeIdx`.
3. **`j` = jump to playing**, added to the one global keydown listener and routed through a
   page-set `keyHooks.jump` so it acts only on the recording page; it runs the same `jumpToPlaying`
   the three jump buttons do.
4. **Resume playback position** via `localStorage` plus a dismissable "Resume at 12:34" chip.

**Safety unchanged.** Rule `viewer-neutralizes-untrusted-input` still holds: `markRanges` builds
text nodes and `<mark>` elements only; the resume chip and counter use constants and `clock()`
numbers; the untrusted `data.video` reaches `localStorage` only as part of the key, never a DOM
sink. A security review confirmed no new vector and that nothing new is fetched.

**Lessons.**

- **Viewer control semantics stay SPEC-owned** (as in 2026-10-viewer-interactive-controls). The
  per-key behavior, the fuzzy-match contract, and the resume behavior live in `SPEC.md` "The HTML
  viewer"; ARCHITECTURE records only the cross-cutting invariants.

- **→ rule `one-global-keydown-listener` (updated).** The global single-key set now includes `j`.
  Like `m`/`p` behind `pipOk`, `j` is gated — on `keyHooks.jump`, present only on the recording
  page — so it stays typeable on the overview. The match-stepping keys (`Enter`/`Shift+Enter`) are
  on the search box's own element listener, not the global one, so they did not widen the global set.

- **→ rule `viewer-position-persists-best-effort` (new).** This is the first viewer state kept across a reload.
  Two invariants a later reader must not weaken: guard every `localStorage` access and degrade to
  "not remembered" (storage can be absent or disabled, especially on `file://`); and key by
  `location.pathname` because every `file://` page shares one opaque storage origin. A position is
  saved only while worth resuming (`rememberPos`: past `MIN_RESUME_S`, not at the finished end),
  which is what makes "open-and-close without playing keeps the old position" and "a finished
  recording reopens at the start" true. A `#t=` deep-link wins over a saved position.

- **The typo cap is a deliberately tuned parameter.** `termTol`'s 0/1/2 buckets separate typo tolerance from
  noise; the matcher test pins each bucket boundary, because a cap made one step too tolerant turns
  search into noise (e.g. `models` would match `module`, `medals`, `motels`) while still passing a
  test that only checks the ≤3 boundary. A caught resume defect (the on-the-way-out save re-saving a
  finished or not-yet-started position) was fixed with the `rememberPos` guard above.

**Touches:** part `viewer`, rule `one-global-keydown-listener` (updated), rule
`viewer-position-persists-best-effort` (new), rule `viewer-neutralizes-untrusted-input` (still holds),
rule `mirror-a-control-through-shared-state` (`j` reuses `jumpToPlaying`, still holds), interface
`command-line interface` (contract `SPEC.md` "The HTML viewer"), `src/lecture_pipeline/viewer.py`,
`tests/test_viewer.py`, `SPEC.md`, `README.md`.
