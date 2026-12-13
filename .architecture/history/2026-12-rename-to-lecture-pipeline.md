# 2026-12 — Renamed the project to `lecture-pipeline`; contract v7 → v8

**Who:** Claude Code, directed by Mischa-O.
**Date:** 2026-12-13 (UTC). Part of preparing the repo to be open-sourced (MIT) as a
portfolio project.

**Change:** the project, package, and three console scripts were renamed to a `lecture-*`
family. Names only — no behavior, flag, output, or layer boundary changed. Version bumped
`0.3.0 → 1.0.0` (first public release). Tests green (146).

## What changed

- **Distribution** `video-to-transcript` → `lecture-pipeline` (`pyproject.toml` `name`,
  `uv.lock` regenerated — deps unchanged, same 45 packages).
- **Package** `video_to_transcript` → `lecture_pipeline` (`git mv`, so file history is kept).
- **Console scripts** `video-to-transcript`/`transcript-viewer`/`transcript-slides` →
  `lecture-transcribe`/`lecture-viewer`/`lecture-slides` (`[project.scripts]`, each `prog=`,
  the `__init__` metadata lookup, `python -m lecture_pipeline`).
- **Docs** SPEC.md, README.md, CLAUDE.md, ARCHITECTURE.md, both SKILL.md, and these History
  entries updated to the new names.
- The two Claude skills keep their own names (`transcript-pipeline`, `distill-lecture`): they
  are not part of the "package + three commands" rename and renaming a skill changes its
  invocation slug.

## Lessons / dead ends

- **One old string mapped to two new ones.** `video-to-transcript` was both the distribution
  name and the transcriber command; after the split the distribution is `lecture-pipeline`
  but the command is `lecture-transcribe`. A blind global replace is wrong — classify each
  occurrence by context (command vs project/dist/repo) first. The unambiguous tokens
  (`video_to_transcript`, `transcript-viewer`, `transcript-slides`) were safe to replace
  globally; `video-to-transcript` was not.
- **A rename is a forward commit, not a history rewrite.** Old commits keep the old
  identifiers; that is correct and was left alone. History is only rewritten for sensitive
  *content*, and this repo's history has none (verified clean before publishing).
- **Renaming before the first public push** keeps the public repo on the final name from its
  first public commit — no redirect, no stale name in the URL.

## Contract version: v7 → v8

The binding `command-line interface` clause names the three console scripts, so renaming them
changed a binding clause: clause `command-line interface · v4 → v5`, contract header `v7 → v8`.
`SPEC.md` (the clause's binding contract) carries the new names. No other Parts/Interfaces/Rules
clause changed — the rename did not move a dependency arrow, a print boundary, or an output
name.

**Touches:** interface `command-line interface` (v4 → v5, script names), every Part line's
`src/lecture_pipeline/*.py` path, `pyproject.toml`, `uv.lock`, `src/lecture_pipeline/__init__.py`,
`src/lecture_pipeline/cli.py`, `SPEC.md`, `README.md`, `CLAUDE.md`,
`.claude/skills/transcript-pipeline/SKILL.md`, `.claude/skills/distill-lecture/SKILL.md`.
