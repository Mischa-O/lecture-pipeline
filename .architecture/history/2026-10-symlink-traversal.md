# 2026-10 — Discovery followed directory symlinks out of the named tree

**Who:** Claude Code, in the initial build, directed by Mischa-O.
**Tried:** finding media in a directory with `Path.rglob`, the shortest recursive walk.
**Believed:** `rglob` would stay within the directory the user named.
**Realized:** on Python 3.12 `rglob` follows directory symlinks, so a symlink inside the
tree would pull in files from outside it — and the tool would then write transcripts
beside those outside files. Paired risk: a symlink planted at an output path would make a
write land outside the tree too.
**Lesson → rule `no-escape-the-named-directory`.** Walk with
`os.walk(path, followlinks=False)` and prune dot-directories, and have `write_transcript`
refuse to write through a symlinked `.json` or `.md`. The tool reads and writes only
inside the directory the user named. Media is untrusted (SPEC "Safety").
**Touches:** rule `no-escape-the-named-directory`, part `cli`, part `output`.
