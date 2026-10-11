# 2026-10 — Output became a single WebVTT file, replacing the JSON+Markdown pair

**Who:** Claude Code, directed by Mischa-O.
**Tried:** the initial build wrote two files per input, a `.json` of segments and a `.md`
of joined text, and the `transcript-cleanup` skill read the `.json`.
**Believed:** a machine-readable transcript needed a structured JSON for the skill and a
separate plain-text Markdown for a person to read.
**Realized:** one WebVTT file carries both the segment timestamps the skill needs for
paragraphing and text a person or a player reads directly, so the JSON and the raw Markdown
were redundant. The skill now reads the `.vtt` and writes a cleaned `clip.clean.vtt` and a
readable `clip.md`; the Markdown needs no `.clean` infix, because the tool no longer writes
a raw `clip.md`.
**Lesson → interface `cli → output` v1 → v2; interface `command-line interface` v1 → v2;
rule `atomic-output-pair` became `atomic-output-write`.** `output_paths(media) -> (.json,
.md)` became `output_path(media) -> .vtt`; `write_transcript` writes one file; `is_done`
checks it. The old `atomic-output-pair` rule treated the JSON/MD pair as one unit so a
half-written pair could not be skipped as complete (`2026-10-non-atomic-pair-write`); with
one file the same hazard is a truncated `.vtt` a later run would skip, so the rule became
`atomic-output-write` — render to a temp sibling, then atomic `os.replace`. The JSON's
provenance fields (`language`, `model`, `duration_seconds`, `generated_at`, `tool_version`)
are gone from the output: the bare `.vtt` records only spoken text and timestamps.

The rule was first retired outright, because the file pair it named was gone.
The whole-change review caught that the hazard it guarded (a later run skipping an
incomplete output as already done) had survived the collapse to one file as a truncated
`.vtt`, so the rule was reshaped to the hazard rather than dropped. **General lesson: a
rule's wording names a construct, but it exists to prevent a hazard. When a structural
change removes the construct, check whether the hazard survives in the new shape and
reshape the rule to it; do not retire the rule just because "the construct is gone."**
**Touches:** interface `cli → output`, interface `command-line interface`, rule
`atomic-output-pair` → `atomic-output-write`, part `output`, part `cli`, part `transcribe`
(a stale docstring), the `transcript-cleanup` skill, `SPEC.md`.
