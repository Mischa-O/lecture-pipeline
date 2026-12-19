# 2026-12 — Agent-agnostic instructions via `AGENTS.md` (contract unchanged, v8)

**Who:** Claude Code, directed by Mischa-O.
**Date:** 2026-12-18 (UTC). Goal: let the user drive the pipeline with their own agent and
model (for example a local model served by LM Studio), not only Claude Code.

**Change:** docs only. Added `AGENTS.md`, a root operating guide for any agent, and made
`CLAUDE.md` import it and carry only the Claude-specific commit/PR trailers. No Python, no
flag, no output, no layer boundary changed. Tests unaffected.

## The decision: no model backend in the package

The first framing considered was to build an in-package LLM client (an OpenAI-compatible
client with LM Studio as the default backend) plus a `lecture-clean` console script, so the
tool itself would call a local model. **Rejected.** It would reverse the standing Intent
("judgment-heavy work lives outside the Python package; the three console scripts stay
deterministic") and make the tool non-deterministic.

The chosen level is lighter and preserves that Intent: the judgment stages are already
instructions an agent follows; the only Claude-specific thing was *where an agent finds
them*. Surfacing them through `AGENTS.md` (the cross-tool convention) lets any framework —
pointed at any model — read and follow the same procedure files. The repo never talks to a
model backend; the user's framework does.

## What changed

- **`AGENTS.md`** (new) — the agent-neutral operating guide: what the repo is, the two
  pipeline procedures, setup, running the tools, tests, conventions.
  Generalized from the old `CLAUDE.md` body; "Claude skill" → "pipeline procedure (readable
  by any agent)". States plainly that the procedures target a capable model and that nothing
  in the repo checks a weaker model's output.
- **`CLAUDE.md`** — reduced to a bare pointer that imports `AGENTS.md` (`@AGENTS.md`); it
  carries no attribution trailers and no personal conventions. Claude Code appends the
  `Co-Authored-By` trailer and the PR footer by default, so the public repo need not state
  them; the maintainer's commit-author identity and push instructions live in a gitignored
  local overrides file, not any tracked file.
- **`SPEC.md`** — project-layout tree lists `AGENTS.md` and retunes the `CLAUDE.md` comment.
- **`ARCHITECTURE.md`** — Intent clause generalized from "stay in a skill" to "stay in agent
  instructions", recording the rejected backend path as an explicit delta and pointing to
  this entry. Header version and the one-line summary left unchanged (see "Contract version"
  below).

## Lessons / dead ends

- **`AGENTS.md` makes the procedures reachable, not reliable on a weak model.** It opens them
  to any agent but does nothing to make a small local model produce faithful output; the
  procedures were written for a strong model. A deterministic faithfulness check (same cue
  count, identical timestamps, well-formed `NOTE` markers on `clip.clean.vtt` vs `clip.vtt`)
  was offered as the companion that would protect a weak local agent, and deferred by the
  user. It is the natural next step if local-model output proves unreliable, and it stays
  deterministic — no model backend in the package.
- **Personal maintainer conventions stay out of the public repo.** Commit-author identity,
  push instructions, and attribution trailers are maintainer/tooling config, not guidance for
  someone cloning the tool. They live in a gitignored local overrides file; tracked `CLAUDE.md`
  is a bare pointer to `AGENTS.md`, and Claude Code supplies its own attribution by default
  (override it in `.claude/settings.json`, not in a tracked file).
- **The `@AGENTS.md` line in `CLAUDE.md` is a deliberate import, not a stray token.** Claude
  Code expands it so the full guide loads; the plain-English pointer above it covers any agent
  that opens `CLAUDE.md` without expanding the import. Do not "fix" it into a restatement —
  that rebuilds the two-homes duplication this change removed.

## Contract version: not bumped (stays v8)

Only the Intent changed — explicitly non-enforced scope prose: the judgment stages are now
stated as agent-neutral instructions surfaced via `AGENTS.md`, not as a Claude-only skill,
with a new guard against adding a model backend to the package. No enforced clause moved: no
Part, Interface, or Rule, and no dependency arrow, print boundary, or output name. By the
test the enforce skill applies — the header ties the version to the clauses it holds the code
to — that is a no-bump change, as in `2026-11-heading-levels.md`, which changed real behavior
but left the version alone because no binding clause moved.

## Follow-up: made the procedures work as skills in Codex too

Tried from Codex, the procedures failed on two counts:

1. **Location.** Codex discovers repository skills under `.agents/skills/` (walking from the
   cwd up to the repo root) and never scans `.claude/`, so the skills were invisible there.
   Codex's docs state it follows symlinked skill folders. Fixed by symlinking
   `.agents/skills/transcript-pipeline` and `.agents/skills/distill-lecture` to the canonical
   `.claude/skills/` folders: one copy of each procedure, discovered by both tools (`/skills` or
   `$name` in Codex; the skill loader in Claude Code). The shared `SKILL.md` format helps — both
   tools load a skill from a `SKILL.md` whose frontmatter carries `name` and `description`.
2. **Wording.** Even as a real Codex skill, the body named Claude-only mechanics: "run the
   `distill-lecture` **skill**" (a Skill-tool call), "hand each lecture to its own **subagent**",
   "this **skill**". Neutralized: "run the X skill" → "follow the X procedure" with its path;
   "subagent" → "worker (in Claude Code, a subagent)", kept optional with the sequential path
   equally correct; "this skill" → "this procedure". The YAML frontmatter stays — both loaders
   read it, and an agent reading the file as plain instructions skips it.

**Rejected:**
- Moving the procedure text to a neutral `procedures/` directory with each `SKILL.md` a stub —
  more indirection for both loaders, which each want a real `SKILL.md` at their own path.
- Copying the folders into `.agents/skills/` — two drifting copies of one procedure.
- Making `.agents/skills/` canonical and symlinking `.claude/skills/` to it — churns every
  reference and fights Claude Code's own `.claude/skills/` loader for no gain.

**Caveat:** the aliases are git symlinks (mode 120000). A Windows checkout without
`core.symlinks=true` materializes them as text files holding the target path, so a Windows
Codex user gets broken skills until symlinks are enabled. Documented, not worked around.

Contract unchanged (still v8): no Part, Interface, or Rule moved; the canonical skill location
held — the `.agents/` aliases and the reworded bodies are additive.

**Touches:** `AGENTS.md` (new; procedures note tightened and a `.agents/skills/` discovery line
added), `CLAUDE.md`, `SPEC.md` (layout tree + `.agents/` entry), `ARCHITECTURE.md` (Intent
clause and its History pointer), `.claude/skills/transcript-pipeline/SKILL.md` and
`.claude/skills/distill-lecture/SKILL.md` (Claude-isms neutralized), `.agents/skills/` (new
symlinks to the canonical folders).
