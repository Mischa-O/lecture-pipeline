# 2026-10 — Could not classify a model-load failure, so stopped trying

**Who:** Claude Code, in the initial build, directed by Mischa-O.
**Tried:** inspecting the exception from `WhisperModel(...)` to tell a mistyped `--model`
from a failed first-run download, so each could get its own tailored message.
**Believed:** faster-whisper would raise distinguishable Hugging Face exception types for
"no such model" versus "offline / network down".
**Realized:** it raises a bare `builtins.ValueError` for a bad name and gives no reliable
signal to separate that from an offline download. A branch on exception type matched
neither case in practice and would misreport whichever it guessed wrong.
**Lesson.** Do not re-add type-sniffing here. Raise one honest `TranscriptError` that
names both causes (check the model name is real; check the machine is online on a first
run) and append the real cause through `one_line`. An unreliable signal is worse than an
honest "it is one of these two".
**Touches:** interface `cli→transcribe`, part `transcribe`.
