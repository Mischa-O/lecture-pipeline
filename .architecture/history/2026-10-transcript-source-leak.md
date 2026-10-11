# 2026-10 — Source filename was derived inside the faster-whisper layer

**Who:** Claude Code, in the initial build, directed by Mischa-O.
**Tried:** carrying the source filename on the `Transcript` by setting `source=path.name`
inside `Transcriber.transcribe`, so the JSON could record which file it came from.
**Believed:** the transcriber already had the path, so it was the convenient place.
**Realized:** that put file-naming knowledge in the one part whose job is faster-whisper
and nothing else, and gave the pure `Transcript` type a field about files. The layer meant
to contain the ASR backend had started to know about I/O.
**Lesson → rule `asr-only-in-transcribe`.** The `source` string is derived in `output.py`
(`build_json(..., source=media.name)`), where output naming lives; `Transcript` carries no
`source` field. `transcribe` knows faster-whisper, `output` knows files, and neither
reaches into the other's job.
**Touches:** rule `asr-only-in-transcribe`, part `transcribe`, part `output`, part `transcript`.
