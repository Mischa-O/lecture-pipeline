# 2026-10 — Added a progress bar without letting transcribe print

**Who:** Claude Code, directed by Mischa-O, who asked for a tqdm bar during a long
transcription and a notice during the first-run model download.
**Tried:** the obvious place to draw the bar is inside `Transcriber.transcribe`, where the
segment generator is drained and the audio position is known.
**Believed:** that was simplest, since the data (duration, each segment's `end`) is right
there.
**Realized:** drawing it there would put user output and a `tqdm` import in the one part
whose job is faster-whisper, breaking `only-cli-prints` and `asr-only-in-transcribe`.
**Lesson → rules `only-cli-prints`, `progress-only-when-interactive`, interface
`cli→transcribe` v2.** `transcribe` takes an optional `progress` callback and calls it per
segment; it still never prints. `cli` owns the `tqdm` bar, creates it lazily on the first
callback (with a default bar when the duration is unusable), draws it on stderr **only when
stderr is a terminal**, and clamps a final segment that ends just past the reported
duration. A redirected run
gets no callback and no bar. `cli` also prints a one-line notice before the first model
load, so a first-run download is explained instead of silent. Added `tqdm>=4`; package
0.1.0 → 0.2.0.
**Touches:** interface `cli→transcribe`, rule `only-cli-prints`, rule
`progress-only-when-interactive`, part `cli`, part `transcribe`, path `pyproject.toml`.
