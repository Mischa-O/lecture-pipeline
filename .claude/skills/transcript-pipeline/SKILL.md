---
name: transcript-pipeline
description: >-
  Take a recording from a raw file to a finished, interactive transcript viewer, and clean
  up transcripts along the way. Use it when asked to process a video or audio recording, to
  clean up, correct, or finalize a transcript, to build a viewer or player page for a
  recording, or when pointed at this repo's workspace/ folder or a clip.vtt it produced. It
  works out which stage each file is at and does only what is left: it transcribes a file
  that has no transcript (after asking where to run that), corrects the transcript and
  restores punctuation, paragraphs, and headings, and builds a self-contained HTML viewer
  (player plus transcript) for each recording and one searchable overview per folder.
---

# Transcript pipeline

This repo turns a recording into a transcript, readable notes, and an interactive viewer:

1. **Transcribe** — `lecture-transcribe` writes `clip.vtt` (raw WebVTT) next to the file.
2. **Clean** — you correct the transcript and write `clip.clean.vtt` and `clip.md`.
3. **Distill** — for a lecture that has a slide deck (`clip.pdf`), the `distill-lecture` procedure
   writes `clip.digest.md` and `clip.annotated.pdf`. It runs by default; skip it only when the
   user asks for **only the HTML with the cleaned transcript**.
4. **View** — `lecture-viewer` writes `clip.html`, and one `index.html` per folder.

When a collection is finished, move each recording's raw inputs into a `raw/` subfolder (see
"Tidy the raw inputs").

You own the whole flow. The command-line steps are tools you run; the cleaning and the
distilling are your judgment. **Figure out which stage each file is at and do only what is
missing** — the pipeline is resumable, and re-running must never redo finished work or lose a
correction.

## The workspace

Recordings live under `workspace/` in the repo (git-ignored, so nothing there is
committed). A folder under it, like `workspace/infosec/`, is one **collection**: its
recordings get one searchable overview page. The user drops in a video (and sometimes a
`.vtt` they already have) and asks you to process it.

Work on `workspace/` by default. If the user points you somewhere else, work there instead.

## Read each file's stage

For a recording `clip.<ext>`, look at its siblings (and inside `raw/`, where finished
originals are moved):

| Present | What is left to do |
|---|---|
| `clip.<ext>` only | transcribe → clean → (distill) → view |
| `clip.<ext>` + `clip.vtt` | clean → (distill) → view |
| `clip.<ext>` + `clip.clean.vtt` (+ `clip.md`) | (distill) → view |
| `clip.<ext>` + `clip.clean.vtt` + `clip.pdf`, no `clip.digest.md` | distill → view |
| `clip.<ext>` + `clip.html` (+ `clip.digest.md` when a deck exists), overview current | done |

Distill applies only to a recording that has a slide deck (`clip.pdf`, or a moved
`raw/clip.pdf`); a recording with no deck skips it. A `clip.vtt` the user supplied themselves
counts as the transcribe step already done — do not re-transcribe it, just clean it. Do the
missing steps, in order, for every recording.

## Step 1 — Transcribe (only when there is no transcript)

Only when a recording has **no `clip.vtt` and no `clip.clean.vtt`** does it need
transcribing, and that is the **only** step that needs the speech model installed. Before
installing anything, ask the user **once** (not per file), because the model is a large
download and some people would rather run it on their own machine:

> Some recordings have no transcript yet, so they need the speech model. Shall I **(a)**
> install it here (`uv sync`) and transcribe in this session, or **(b)** give you the
> command to run on your own machine? If you run it yourself, drop the `.vtt` files back
> into the folder and I'll take it from there.

- **(a)** Run `uv sync`, then `uv run lecture-transcribe <folder> --language <code>` (ask
  the language if it is not English). This downloads the model on the first run.
- **(b)** Tell them the exact command and stop at this step for those files. Pick up at
  cleaning once the `.vtt` files appear.

Never ask this when every recording already has a transcript.

## Step 2 — Clean the transcript

faster-whisper produces a usable draft, but it mishears words (names, jargon, homophones)
and its punctuation and paragraphing are rough. You have the whole transcript as context,
so the right correction is usually clear from the surrounding sentences.

1. Read the whole `clip.vtt` before changing anything.
2. **Correct misheard words** — terms, names, technical words from context; homophones
   (`their`/`there`, `to`/`too`); words run together or split apart.
3. **Restore punctuation and sentence boundaries** — the commas, periods, and question
   marks the phrasing implies; join lines split mid-sentence; start a sentence at each new
   thought.
4. **Paragraph it** — group sentences by topic; a long gap between cues usually marks a
   break. Mark each paragraph start with a `NOTE para` in `clip.clean.vtt` (below), so the
   viewer breaks the full text into paragraphs instead of one block.
5. **Add headings where they help** — give a transcript that moves through distinct topics a
   title and short section headings. Within a section that covers distinct sub-topics, add
   sub-headings under its heading. A short, single-topic transcript needs none.
6. **Remove filler and false starts** — an "um", a repeated word, or a restarted sentence,
   when removing them does not change the meaning.

### What not to do

- Do not add content the speaker did not say: no invented sentences, no summaries, and no
  heading that asserts something unspoken. A heading labels a passage that is there.
- Do not change the speaker's wording, dialect, or meaning. Correct what the transcriber
  got wrong, not how the speaker chose to talk.
- When a word is genuinely unintelligible and context does not settle it, keep the draft's
  best guess rather than invent a replacement.

### Write two files, and leave `clip.vtt` untouched

- **`clip.clean.vtt`** — the same cues and timestamps as `clip.vtt`, text corrected. Keep
  the `WEBVTT` header, one cue per timestamp range, and a blank line between cues. Carry the
  title and headings as `NOTE` blocks so the viewer can show them, each on its own, with a
  blank line around it:
  - `NOTE title: <the document title>` once, near the top (the `# Title` from the Markdown).
  - `NOTE heading: <section title>` right **before the cue where that section starts** (one
    per `##` heading). The viewer places the heading above that cue in time.
  - `NOTE subheading: <sub-topic title>` the same way for a sub-section within a section (one
    per `###` heading). The viewer shows it smaller, nested under its heading. Only inside a
    section — never before the first `NOTE heading:`, so a sub-heading always has a parent.
  - `NOTE para` (no value) right **before the cue that starts a new paragraph**, at the
    logical breaks you made in the Markdown. The viewer opens a new paragraph there in its
    full-text view. A cue that starts a section or sub-section needs only its `NOTE heading:`
    or `NOTE subheading:`, which already begins a paragraph.
  Use the same headings, sub-headings, and paragraph breaks as the Markdown, so the two agree.
- **`clip.md`** — the corrected transcript as a Markdown document, with the same headings and
  sub-headings (as `##` and `###`) and no timestamps.

An example `clip.clean.vtt`:

```
WEBVTT

NOTE title: Week Three — Dynamic Programming

NOTE heading: Recap

00:00:01.752 --> 00:00:06.892
Last week we built the recurrence; today we make it fast.

NOTE heading: Memoization

00:04:12.300 --> 00:04:17.010
The idea is to store each subproblem's answer the first time we compute it.

NOTE subheading: Top-down vs bottom-up

00:05:30.000 --> 00:05:36.500
Top-down recurses and caches; bottom-up fills a table in order.

NOTE para

00:06:10.000 --> 00:06:15.000
Either way, each subproblem is solved once.
```

### Doing many lectures (optional)

Each lecture is independent. If your framework can run work in parallel and it is worthwhile
(many files, or a long run), give each lecture its own worker (in Claude Code, a subagent) and
run them in parallel. One worker owns one lecture end to end — it cleans and then distills that
lecture — so the clean and the distill for a lecture never split across workers. Doing them
yourself, one after another, is equally correct.

## Step 3 — Distill the lecture (only when it has a slide deck)

A lecture with a slide deck (`clip.pdf` beside the recording) is also distilled into readable
notes — a `clip.digest.md` and a `clip.annotated.pdf`. Follow the **`distill-lecture`**
procedure (`.claude/skills/distill-lecture/SKILL.md`) for it: that procedure reads the slide
text and `clip.clean.vtt`, writes the digest and the per-slide notes, and assembles the
annotated PDF.

Distill **by default**. Skip it only when the user asked for *only the HTML with the cleaned
transcript*, or when the recording has no `clip.pdf`. A lecture that already has both
`clip.digest.md` and `clip.annotated.pdf` is done; redo only when asked.

## Step 4 — Build the viewers

Once a recording has its `clip.clean.vtt` (or at least a `clip.vtt`), build the viewer for
its whole collection folder:

```
uv run lecture-viewer workspace/<collection>
```

This writes `clip.html` next to each recording (the viewer prefers `clip.clean.vtt` and
falls back to the raw `clip.vtt`) and rebuilds the folder's `index.html` — the overview
that searches across every recording in the folder. Run it per collection folder. Because
the overview is rebuilt from whatever the folder holds, a new recording appears in it on
the next run; use `--force` only to rebuild pages whose transcripts you changed.

Each `clip.html` is self-contained and references its video by name, so moving the video
and its `.html` (and `.vtt`) together to another folder keeps it working. The overview
references every video in its folder, so it stays in place.

## Tidy the raw inputs

When a collection is finished — every recording cleaned, distilled where it has a deck, and
viewed — move each recording's **raw inputs** into a `raw/` subfolder of the collection, so
the folder shows the finished artifacts and keeps the originals out of the way:

- the raw transcript `clip.vtt` (the uncleaned draft), and
- the raw slide deck `clip.pdf`.

**Leave the video and audio in the collection folder** — the viewer plays them by name from
there, so moving them would break every page. Leave the finished artifacts in place too:
`clip.clean.vtt`, `clip.md`, `clip.digest.md`, `clip.annotated.pdf`, `clip.html`, and
`index.html`.

Move the specific files per recording — never a `*.vtt` glob, which would also sweep up the
cleaned `clip.clean.vtt`:

```
mkdir -p workspace/<collection>/raw
mv workspace/<collection>/clip.vtt workspace/<collection>/clip.pdf workspace/<collection>/raw/
```

Move only a file that is there: a recording with no deck moves just its `clip.vtt`. A
recording whose originals are already in `raw/` is done — do not move it again.
