"""The one error type the tool raises for an expected, user-facing failure.

Every message is a plain line the user can act on. The CLI is the only place that
prints it (see cli.main), so no internals or tracebacks reach the user.
"""


class TranscriptError(Exception):
    """A prerequisite is missing or an input is wrong. Its message is the user line."""


def one_line(cause: object) -> str:
    """Collapse whitespace (newlines included) to single spaces, so a reported cause stays
    on one line. Falls back to the type name when the message is empty, so the user never
    sees empty parentheses."""
    collapsed = " ".join(str(cause).split())
    return collapsed or type(cause).__name__
