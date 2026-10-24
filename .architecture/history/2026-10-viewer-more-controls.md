# 2026-10 — The viewer gained more player controls and PiP; contract v5 → v6

**Who:** Claude Code, directed by Mischa-O.
**Date:** 2026-10-24 (UTC).
**Change (uncommitted):** `viewer.py`'s inline `_CSS`/`_JS` grew more browser-side controls,
with `SPEC.md`/`README.md`/`tests` updated. **No Python interface signature changed** — no new
part, no new interface. This bumps the contract v5 → v6 because it edits a binding rule
(`one-global-keydown-listener`) and adds two (`capability-gated-control-rendering`,
`mirror-a-control-through-shared-state`); the preamble requires the version bump and this
entry.

What changed:

1. **More global single-key shortcuts** in `buildPlayer`'s one `document` keydown: space →
   play/pause; `ArrowLeft`/`ArrowRight` → seek ∓`SEEK_STEP` (= 5s); `m`/`p` →
   picture-in-picture. Guard order: yield to a focused `INPUT`/`TEXTAREA`; yield on any
   meta/ctrl/alt modifier; then, for space/arrows only, yield when the `<video>` itself is
   focused (it handles those natively and identically) or when no recording is loaded
   (`!videoEl.src`, so the overview's results list still scrolls).
2. **PiP button** left of the speed buttons (title "Picture-in-picture"), rendered only where
   `pipOk` — standard `document.pictureInPictureEnabled`, else Safari
   `webkitSupportsPresentationMode`. The `m`/`p` keys share the same `pipOk` gate. `togglePip`
   uses the standard API with a `webkitSetPresentationMode` fallback.
3. **Ctrl/pinch-wheel zoom** moved from the transcript pane to `document` (zooms the left
   pane's text from anywhere).
4. **Three synced "Jump to playing" buttons** (toolbar, player row via `player.controls`,
   full-width transcript foot `.jump-bottom`) in a `jumps` array; `follow(on)` toggles all;
   all re-couple on click.
5. **Centering:** play-follow and jump now center the active line
   (`scrollIntoView({block:"center"})`, was `"nearest"`).
6. **Status-line split:** the per-recording player's status/time line was removed. Only the
   overview keeps a `.now` line — it names the recording playing, and for a search hit also its
   time, because one shared player serves the whole overview and must show which recording is playing.
7. **CSS rename** `.speeds` → `.controls`/`.ctl`; speed buttons 13 → 15px.

**Safety unchanged.** Rule `viewer-neutralizes-untrusted-input` still holds: every new sink
takes numbers or trusted constants (`SEEK_STEP`, `playbackRate`, presentation-mode strings);
the one untrusted value on the overview, `v.title`, still reaches the DOM via `textContent`.

**Lessons.**

- **Viewer control semantics stay SPEC-owned** (as in 2026-10-viewer-interactive-controls).
  ARCHITECTURE records only cross-cutting invariants, not per-key behavior; the contract is
  `SPEC.md` "The HTML viewer" (README echoes it).

- **→ rule `one-global-keydown-listener` (updated).** The global single-key set is now `f`,
  space, `ArrowLeft`/`ArrowRight`, `m`/`p`, digits `1`–`5` — not just `f` and the digits. The
  rule text was drifting from the code (a conformance pass reported the drift); it now lists the full
  set and re-states the deliberate, user-chosen WCAG 2.1.4 tradeoff for the whole expanded set,
  still mitigated by the typing/modifier guard. The two by-design extra yields for space/arrows
  (focused `<video>`; unloaded overview) and the `pipOk` gate on `m`/`p` are part of the rule
  so a later reader does not "simplify" them away.

- **→ rule `capability-gated-control-rendering` (new).** The PiP button is the viewer's first
  control omitted by feature detection (`pipOk`), and its keyboard shortcut shares the same
  gate. The sanctioned way to add a may-be-unsupported control: one detection flag, button and
  shortcut both read it; the action uses the standard API with a vendor fallback.

- **→ rule `mirror-a-control-through-shared-state` (new).** The three "Jump to playing"
  buttons are one control in three DOM places — one `jumps` array, one `follow` state, one
  click behavior — the sanctioned way to add a multi-site control, instead of per-site copies
  that drift out of sync.

**Touches:** part `viewer`, rule `one-global-keydown-listener` (updated), rule
`capability-gated-control-rendering` (new), rule `mirror-a-control-through-shared-state` (new),
rule `viewer-neutralizes-untrusted-input` (still holds), interface `command-line interface`
(contract `SPEC.md` "The HTML viewer"), `src/video_to_transcript/viewer.py`,
`tests/test_viewer.py`, `SPEC.md`, `README.md`.
