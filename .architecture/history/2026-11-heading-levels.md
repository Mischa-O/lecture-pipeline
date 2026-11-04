# 2026-11 — Headings carry a level; sub-headings; no contract bump

**Who:** Claude Code, directed by Mischa-O.
**Date:** 2026-11-04 (UTC). Follow-up on the same uncommitted v7 batch as
`2026-11-distill-lecture-stage` (that entry is at its 8 KB budget, so this is a separate file).

**Change (uncommitted):** the clean WebVTT format gained a fourth `NOTE` marker,
`NOTE subheading:`, and headings now carry a level (2 = section, 3 = sub-section). Tests green
(146).

## What changed

- **transcript**: `Heading` gained `level: int = 2` (2 = `NOTE heading:` section title, 3 =
  `NOTE subheading:` within a section). Defaulted field — not a signature change.
- **output** `read_vtt`: `NOTE subheading:` parses as a level-3 `Heading`, placed on the next cue
  exactly like `NOTE heading:`; `absorb_note` folds both into one `key in ("heading",
  "subheading")` arm with `pending_heading_level`. The clean format now has four markers:
  `NOTE title:`, `NOTE heading:`, `NOTE subheading:`, `NOTE para`.
- **viewer**: `_video_cues` emits `h` (text) on a heading cue plus `hl` only when the level is
  not 2; JS `headingEl(c)` renders `<h3 class="heading subheading">` for `c.hl === 3` else
  `<h2 class="heading">`; a `.heading.subheading` CSS rule. A sub-heading cue still opens a new
  paragraph in full text (both set `c.h`).
- Skill layer, SPEC.md, README, CLAUDE.md updated (not package code).

## Lessons / dead ends

- **"Emit a key only when non-default" idiom.** `_video_cues` omits `hl` for the common level 2;
  the viewer treats an absent `hl` as level 2. The two sides are coupled by that default: a
  future heading level N needs both a `_video_cues` emit branch and a matching arm in JS
  `headingEl`. `c.hl === 3` is an exact match, so a level 4 emitted only on the Python side would
  wrongly render as `<h2>`. (Dead end a future agent would likely retry — extend both halves.)
- **`headingEl` is the single owner of heading-tag rendering.** Both the line-by-line and the
  full-text views route through it. Do not reintroduce an inline `el("h2", …)` at a render site;
  that was how the code was structured before this change and would re-split the ownership. (Same
  principle as rule `mirror-a-control-through-shared-state`.)
- **A sub-heading must sit under a section heading**, never before the first `NOTE heading:`, or
  the viewer emits an `<h3>` directly under the page `<h1>` — a heading-order break for screen
  readers (WCAG 1.3.1). The cleaning skill is instructed accordingly; the viewer renders the
  level it is given and does not repair order.

## Contract version: not bumped (stays v7)

No binding Parts/Interfaces/Rules clause changed, so v7 stays accurate (same reasoning as the
distill entry's notes-page follow-up):

- The binding `command-line interface · v4` clause defers the WebVTT format to `SPEC.md` and does
  not enumerate markers ("do not restate its field list"), so a fourth marker does not touch it —
  not stale.
- `Heading` gained a *defaulted* field; `read_vtt -> VttDocument` and the `viewer` render
  signatures are unchanged, so interface `output → transcript` and the `transcript`/`output`/
  `viewer` Part lines (none enumerate `Heading`'s fields) are unchanged.
- The new viewer DOM sink stays inside rule `viewer-neutralizes-untrusted-input`: `el("h3", …)`
  writes untrusted text via `textContent`, a trusted constant `class`, and a numeric `hl`.
- The only ARCHITECTURE.md edit was the now-incomplete marker enumeration in the **nonbinding**
  Intent prose, reworded to defer the marker set to `SPEC.md` so it cannot go stale again.

These three viewer invariants were kept in History, not promoted to a binding Rule: a new Rule is
itself a Rules change that would force an unwarranted version bump, and they are viewer-local
render idioms rather than a cross-cutting contract.

**Touches:** part `transcript`, part `output`, part `viewer`, interface `output → transcript`
(unchanged — defaulted field), interface `command-line interface` (deferral to SPEC still holds),
rule `viewer-neutralizes-untrusted-input` (still holds), rule `mirror-a-control-through-shared-state`
(related principle), the Intent marker enumeration, `src/video_to_transcript/transcript.py`,
`src/video_to_transcript/output.py`, `src/video_to_transcript/viewer.py`, `SPEC.md`,
`.claude/skills/transcript-pipeline/SKILL.md`, `README.md`, `CLAUDE.md`.
