# 2026-10 — Writing JSON then MD could leave a half-written pair

**Who:** Claude Code, in the initial build, directed by Mischa-O.
**Tried:** writing the `.json` and then the `.md` in sequence, the straightforward order.
**Believed:** both writes would succeed, so a stale leftover could not arise.
**Realized:** if the `.md` write failed (a full disk, a permission change), the run left a
fresh `.json` beside a stale or missing `.md`. The skip check (`is_done`) needs both files
present, so the next run would see the fresh `.json`, judge the pair complete, and never
redo the failed `.md` — a silent stale transcript.
**Lesson → rule `atomic-output-pair`.** Treat the two files as one unit: refuse both
symlinks before writing either, write the `.json`, then write the `.md`, and on an `OSError`
from the `.md` write unlink the fresh `.json`. Either both files are written, or neither is.
**Touches:** rule `atomic-output-pair`, part `output`.
