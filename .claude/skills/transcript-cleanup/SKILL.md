---
name: transcript-cleanup
description: >-
  Correct a transcript produced by the video-to-transcript tool and turn it into a
  readable Markdown document. Use it when asked to clean up, correct, fix, or finalize a
  transcript, or when pointed at a clip.vtt that this repo's tool generated. It reads the
  WebVTT cues, corrects words the transcriber misheard using the surrounding context,
  restores punctuation and paragraphs, adds headings where they help, and writes a cleaned
  clip.clean.vtt and a readable clip.md next to the source.
---

# Transcript cleanup

faster-whisper produces a usable draft, but it mishears words (names, jargon,
homophones), and its punctuation and paragraphing are rough. You have the whole
transcript as context, so the right correction for a misheard word is usually obvious
from the sentences around it.

## Input

The `video-to-transcript` tool's output for one media file:

- `clip.vtt` — a WebVTT transcript: one cue per segment, each with a start time, an end
  time, and the text. The timestamps show where one thought ends and the next begins,
  which guides paragraphing.

When given a directory, clean every transcript in it, searching subdirectories
recursively to match the tool's directory walk. If a target has no `clip.vtt`, say so in
one line and do nothing — there is no transcript to clean.

## What to do

1. Read the whole transcript before changing anything.
2. Correct words the transcriber got wrong. Fix misheard terms, names, and technical
   words from context; fix homophones the transcriber chose wrong (`their`/`there`,
   `to`/`too`); join or split words it ran together or broke apart.
3. Restore punctuation and sentence boundaries. Add the commas, periods, and question
   marks the speaker's phrasing implies. Join lines the transcriber split mid-sentence.
   Start a new sentence where a new thought begins.
4. Paragraph it for reading. Group sentences into paragraphs by topic; a long gap
   between cues in the VTT usually marks a paragraph break.
5. Add headings where they help. Give a transcript that moves through distinct topics a
   title and short subheadings that label each topic, so it is easy to scan. A short
   transcript on one topic needs no headings.
6. Remove filler and false starts (an "um", an "uh", a repeated word, a restarted
   sentence) when removing them does not change the meaning.

## What not to do

- Do not add content the speaker did not say. You are correcting a transcript, not
  writing one: no invented sentences, no summaries, and no heading that asserts something
  that was not spoken. A heading labels a passage that is there; it does not add a claim.
- Do not change the speaker's wording, dialect, or meaning. Correct what the transcriber
  got wrong, not how the speaker chose to talk.
- When a word is genuinely unintelligible and context does not settle it, keep the
  draft's best guess rather than invent a replacement.

## Working in parallel (optional)

You can clean each file without reference to any other. If you can delegate work and
judge it worthwhile (many files, or a long run), hand each file to a separate, smaller
model and clean them in parallel to save time and cost. Cleaning the files yourself, one
after another, is equally correct. Whoever does the work follows the steps above.

## Output

Write two files next to the source, and leave the original `clip.vtt` untouched so the raw
draft stays available:

- `clip.clean.vtt` — the same cues and timestamps as `clip.vtt`, with the text corrected.
  Keep the `WEBVTT` header, one cue per timestamp range, and a blank line between cues.
- `clip.md` — the corrected transcript as a readable Markdown document, with headings
  where they help and no timestamps or metadata.
