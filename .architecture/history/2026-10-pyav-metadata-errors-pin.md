# 2026-10 — Unpinned PyAV broke decoding on the first file

**Who:** Claude Code, in the initial build, directed by Mischa-O.
**Tried:** depending on `faster-whisper` with no pin on its transitive `av` (PyAV), the
obvious minimal dependency list.
**Believed:** faster-whisper declares `av>=11`, so resolving `av` freely would be safe.
**Realized:** faster-whisper calls `av.open(metadata_errors=...)`, an argument a later
PyAV removed. uv resolved a PyAV new enough to have dropped it, so every decode raised
`av.open() got an unexpected keyword argument 'metadata_errors'` — the tool failed on the
first file while importing cleanly. Also, on Python 3.14 the capped `av` has no wheels, so
uv would build PyAV from source and need ffmpeg dev libraries, breaking "no system
ffmpeg".
**Lesson → rule `keep-av-and-faster-whisper-pinned`.** Pin `av>=11,<14.3` (still has the
argument, still ships wheels), cap `requires-python <3.14`, and `uv.lock` pins the exact
build. Re-check the two assumptions before loosening either cap. The same read capped
`faster-whisper>=1.0,<2`, because the language check reads its private
`tokenizer._LANGUAGE_CODES`, which a major version may move.
**Touches:** rule `keep-av-and-faster-whisper-pinned`, path `pyproject.toml`.
