# 2026-10 — The viewer grew five interactive player/reading controls

**Who:** Claude Code, directed by Mischa-O.
**Date:** 2026-10-24 (UTC).
**Change:** `viewer.py`'s inline `_CSS`/`_JS` gained five browser-side controls, four shared
by both page kinds through new JS helpers `buildPlayer` / `buildSplitter` / `addZoom` /
`mountPanes`; the fifth (play-follow) is per-recording only:
1. `f`-key fullscreen of the video.
2. Playback-speed buttons + digit keys `1`–`5`; the chosen rate survives a media `src` swap
   (the collection page's recording switch) because it is also set on `defaultPlaybackRate`.
3. Ctrl/pinch-wheel transcript text zoom through a `--tscale` CSS variable on `#left`.
4. A draggable pane splitter.
5. Async play-follow: a manual scroll decouples the transcript; a "Jump to playing" button
   re-couples it.

**No Python interface signature changed.** No new part, no new interface. Rule
`viewer-neutralizes-untrusted-input` still holds: every new DOM/CSS sink takes only numbers
or trusted constants (`--tscale`, `grid-template-columns`, `playbackRate`), never transcript
text or the video filename.

**Lessons.**

- **The viewer's interactive behavior is SPEC-owned, not ARCHITECTURE-owned.** The controls
  are page behavior; their contract is `SPEC.md` "The HTML viewer" (README echoes it).
  ARCHITECTURE does not restate per-key or per-control semantics, the same way the
  `command-line interface` clause defers flag semantics to SPEC. ARCHITECTURE records only
  the cross-cutting invariants (the two new rules below).

- **→ rule `splitter-constants-match-css-grid` (new).** The CSS owns the default two-pane
  layout (`#app` `grid-template-columns: minmax(320px,1fr) 8px minmax(400px,1.3fr)`). The
  splitter's JS holds `LEFT_MIN=320`, `RIGHT_MIN=400`, `SPLITTER_PX=8`, which MUST equal
  those CSS numbers and are tied to them only by a comment. `clampLeft` uses them to clamp a
  drag; the JS sets an inline `grid-template-columns` override only while dragging and clears
  it with `removeProperty` to fall back to the CSS default. A future edit to the CSS grid
  that does not update the JS constants silently makes the drag clamp disagree with the
  rendered columns.

- **→ rule `one-global-keydown-listener` (new).** Page-global shortcuts live in a single
  `document` `keydown` listener inside `buildPlayer`, guarded against a focused
  `INPUT`/`TEXTAREA` and modifier combos. Add future shortcuts there, not as a second global
  listener (the search box keeps its own element-level listener; that is not the global one).

- **Deliberate tradeoff (user-chosen):** the single-key shortcuts (`f`, digits `1`–`5`) are
  global and neither focus-gated behind an opt-in nor remappable, so they do not meet
  WCAG 2.1.4 (Character Key Shortcuts). This was Mischa-O's explicit request for frictionless
  keys, mitigated by the typing/modifier guard. Recorded so a later "accessibility fix" does
  not silently disable the requested behavior; gate or remove only if the user reverses the
  request.

- **Test idiom (extends the existing "proven on a real run, not mocked" convention).** The
  viewer's browser behavior is guarded two ways: string-presence asserts over the emitted
  script/style, plus `node` subprocess checks — the existing `node --check` parse test, and a
  new test that extracts the pure `clampLeft` function and its constants from the emitted
  script and runs them in `node` to pin the clamp arithmetic (a string-presence assert cannot
  tell a correct clamp from an inverted one). Both `node` tests `pytest.skip` when `node` is
  absent. jsdom was used only out-of-tree for verification and deliberately kept OUT of the
  committed suite: the repo has no node package management and is uv-only, so there is no
  manifest to declare a jsdom dependency in.

**Touches:** part `viewer`, rule `viewer-neutralizes-untrusted-input`, rule
`splitter-constants-match-css-grid` (new), rule `one-global-keydown-listener` (new),
interface `command-line interface` (contract `SPEC.md` "The HTML viewer"),
`src/video_to_transcript/viewer.py`, `tests/test_viewer.py`, `SPEC.md`, `README.md`.
