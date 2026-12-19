---
name: distill-lecture
description: >-
  Turn a lecture's slide deck and cleaned transcript into dense notes of what the lecturer
  said — faster to read and more information-dense than the transcript — in two forms: a
  standalone digest (clip.digest.md), and the deck with a notes page after each slide
  (clip.annotated.pdf). Use it when a recording in the workspace has a slide PDF
  (clip.pdf) beside its clip.clean.vtt and you are asked to distill, summarize, or make
  readable notes from a lecture, or when the transcript-pipeline skill reaches the distill
  step. It reads the slide text and the cleaned transcript, writes the digest and the
  per-slide notes, and calls lecture-slides to assemble the annotated PDF.
---

# Distill a lecture

A lecture recording has a slide deck (`clip.pdf`) and a cleaned transcript
(`clip.clean.vtt`). This procedure turns the two into dense notes of **what the lecturer said**,
so reading them replaces watching. It writes two files:

- **`clip.digest.md`** — a standalone, dense read of everything important the lecturer said,
  in roughly the order they said it. A distillation, not a transcript copy; organized by the
  talk's own flow, not one heading per slide. Slide numbers appear inline and sparse —
  `…(slide 12)` — only where the slide is worth a look.
- **`clip.annotated.pdf`** — the original deck untouched, with a notes page inserted after
  each slide that carries what the lecturer said about it. You look at the slide, then read
  the notes.

Both come from the same distilled material. The judgment — reading, aligning, condensing —
is yours; two commands do the mechanical parts.

## When a lecture is ready

Distill a recording only when it has **both** `clip.pdf` and a transcript. Prefer
`clip.clean.vtt`; a raw `clip.vtt` works but carries every mishearing, so clean first when
you can. A recording with no `clip.pdf` is not a distill job — skip it. A recording that
already has `clip.digest.md` and `clip.annotated.pdf` is done; redo only when asked.

Fail with one plain line when asked to distill a lecture with no deck or no transcript, and
name which is missing.

## Step 1 — Read the deck and the transcript

Get the slide text:

```
uv run lecture-slides text workspace/<collection>/clip.pdf
```

This prints a JSON list, one `{"slide": N, "text": "..."}` per slide, in order. Read the
whole `clip.clean.vtt` too. When a slide's point is a figure or diagram the extracted text
does not capture, open that page of the PDF and look at it.

## Step 2 — Distill (the judgment)

Speech is long because it is redundant, not because it is dense: a lecturer restarts
sentences, repeats a point three ways, fills with "so, basically, right", and returns to a
slide later. Strip that and keep the information, so the result is shorter **and** denser
than the transcript.

Keep every *distinct* thing the lecturer said — each explanation, example, definition, and
caveat. Do not keep the redundancy. Rewrite; never paste transcript sentences.

Produce two things from the same material:

**The digest (`clip.digest.md`)** — one continuous read, in the lecturer's delivery order
(their sequencing is deliberate, so keep it). Organize it by the talk's own flow,
not one heading per slide. Reference a slide inline and sparingly — `…(slide 12)` — only
where the slide is worth looking at (a figure, or a point left on the slide unspoken). It
must read on its own, without the deck. Start it with the lecture title, the date, the
source files, and a version line.

**The per-slide notes** — for each slide, **bullet points** of what the lecturer said about
it, one point per line (each line becomes one bullet), merging anything they said when they
returned to it later. **Do not restate the slide's own bullets**; the reader
has the slide in front of them. Name slide content only where a point makes no sense without
it. Make an exam flag its own bullet (`exam: …`). A slide the lecturer did not discuss gets no
notes.

## Step 3 — Write the digest and assemble the annotated PDF

Write `clip.digest.md` directly.

For the annotated PDF, write the per-slide notes to a temporary JSON file — a list of
`{"slide": N, "notes": "..."}` objects, one per slide you have notes for (a slide with no
notes is simply left out). Name the temp file for the lecture (e.g. `<clip>.notes.json` in a
temp directory), not a fixed path, so lectures distilled in parallel never collide. Then
assemble and remove the temp file:

```
uv run lecture-slides annotate workspace/<collection>/clip.pdf --notes /tmp/<clip>.notes.json
```

This writes `clip.annotated.pdf` beside the deck: every original slide, then a notes page for
each slide that has notes, on a page the size of the slides. Each line of a slide's notes
renders as one bullet in a large font. Pass `--force` to rebuild an existing annotated PDF.

## Doing several lectures

Each lecture is independent, so they distill in parallel: give each its own worker (in Claude
Code, a subagent). When a lecture also needs cleaning, the **same** worker does the cleaning
and then the distill, so one worker owns one lecture end to end. Doing them yourself, one after
another, is equally correct.
