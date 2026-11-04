"""The slide-deck side of the distill stage: read a lecture deck's per-slide text, and write
an annotated deck — every original slide kept intact, with a notes page inserted after a slide
that has notes. This is the only module that imports pypdf and reportlab, the way `transcribe`
is the only one that imports faster-whisper; both are imported lazily, so a missing install is
reported as one plain line (see `errors.TranscriptError`) rather than an import-time traceback.

The `distill-lecture` skill owns the judgment: it reads the slide text and the cleaned
transcript, writes the per-slide notes, and calls here to assemble the PDF. This module makes
no such judgment and prints nothing; it returns data or raises, and an entry point reports.
"""

from __future__ import annotations

import io
from pathlib import Path
from xml.sax.saxutils import escape

from .errors import TranscriptError, one_line
from .output import annotated_pdf_path, write_bytes_atomically

_PYPDF_HINT = "pypdf is not installed. Run: uv sync"
_REPORTLAB_HINT = "reportlab is not installed. Run: uv sync"


def read_slide_texts(slides_pdf: Path) -> list[str]:
    """The text of each slide in order, whitespace collapsed — one string per page, empty for
    a slide that carries only images. Fails with one plain line when the file is missing, is
    not a readable PDF, or a page's text cannot be extracted."""
    reader = _open_pdf(slides_pdf)
    texts: list[str] = []
    for page in reader.pages:
        try:
            raw = page.extract_text() or ""
        except Exception as error:  # a page whose text will not extract fails the read, named
            raise TranscriptError(
                f"could not read text from {slides_pdf.name}: {one_line(error)}"
            ) from error
        texts.append(" ".join(raw.split()))
    return texts


def slide_count(slides_pdf: Path) -> int:
    """The number of slides (pages) in the deck. Fails with one plain line when the file is
    missing, is not a readable PDF, or pypdf is not installed."""
    return len(_open_pdf(slides_pdf).pages)


def write_annotated_pdf(slides_pdf: Path, notes: list[str], out_path: Path | None = None) -> Path:
    """Write the annotated deck and return its path: every original slide page, each followed
    by a generated notes page when its notes string is non-empty. `notes[i]` is slide `i`'s
    notes; its length must equal the deck's page count. The default `out_path` is the deck's
    `<stem>.annotated.pdf` sibling. Fails with one plain line on a count mismatch or an
    unreadable deck."""
    reader = _open_pdf(slides_pdf)  # guards the pypdf import and read, so both fail as one line
    from pypdf import PdfReader, PdfWriter

    page_count = len(reader.pages)
    if len(notes) != page_count:
        raise TranscriptError(
            f"the deck {slides_pdf.name} has {page_count} slide(s) but {len(notes)} note(s) "
            "were given; there must be exactly one note entry per slide."
        )
    out = out_path or annotated_pdf_path(slides_pdf)

    writer = PdfWriter()
    for index, source_page in enumerate(reader.pages):
        writer.add_page(source_page)
        note = notes[index].strip()
        if not note:
            continue
        notes_pdf = PdfReader(io.BytesIO(_render_notes_page(index + 1, note)))
        for notes_page in notes_pdf.pages:
            writer.add_page(notes_page)

    buffer = io.BytesIO()
    writer.write(buffer)
    write_bytes_atomically(out, buffer.getvalue())
    return out


def _open_pdf(slides_pdf: Path):
    """A `pypdf.PdfReader` for the deck with its page tree resolved, or one plain line naming
    the missing file, a symlinked path, a missing or unimportable pypdf, or an unreadable PDF
    (a corrupt or encrypted deck included). pypdf resolves pages lazily, so the page tree is
    forced here, inside the guard, rather than failing later outside it."""
    if not slides_pdf.exists():
        raise TranscriptError(f"no such slide deck: {slides_pdf}")
    if slides_pdf.is_symlink():  # no-escape-the-named-directory, as read_vtt does on its source
        raise TranscriptError(f"refusing to read through the symlink {slides_pdf}")
    try:
        from pypdf import PdfReader
    except ModuleNotFoundError as error:
        raise TranscriptError(_PYPDF_HINT) from error
    except ImportError as error:  # installed but won't load, e.g. a broken dependency
        raise TranscriptError(f"pypdf failed to load: {one_line(error)}") from error
    try:
        reader = PdfReader(str(slides_pdf))
        len(reader.pages)  # force the lazy page tree now, so a decryption/parse error fails here
    except Exception as error:
        raise TranscriptError(
            f"could not read {slides_pdf.name} as a PDF: {one_line(error)}"
        ) from error
    return reader


def _render_notes_page(slide_number: int, note: str) -> bytes:
    """A notes page (A4 portrait) for one slide: a "Slide N" header, then the note rendered as
    paragraphs and bullet lines. reportlab flows a long note onto further pages. Returns the
    page(s) as PDF bytes. Every line is XML-escaped, so a stray `<`, `>`, or `&` in the note
    is shown literally rather than read as reportlab markup."""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import cm
        from reportlab.platypus import (
            ListFlowable,
            ListItem,
            Paragraph,
            SimpleDocTemplate,
            Spacer,
        )
    except ModuleNotFoundError as error:
        raise TranscriptError(_REPORTLAB_HINT) from error
    except ImportError as error:  # installed but won't load, e.g. a broken dependency
        raise TranscriptError(f"reportlab failed to load: {one_line(error)}") from error

    styles = getSampleStyleSheet()
    body = styles["BodyText"]
    body.spaceAfter = 6
    header = styles["Heading2"]

    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4, title=f"Slide {slide_number} notes",
        leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
    )
    story: list[object] = [Paragraph(f"Slide {slide_number}", header), Spacer(1, 0.3 * cm)]
    for block in _note_blocks(note):
        if block["bullets"]:
            story.append(ListFlowable(
                [ListItem(Paragraph(_xml_text(item), body)) for item in block["lines"]],
                bulletType="bullet", leftIndent=12,
            ))
        else:
            story.append(Paragraph(_xml_text(" ".join(block["lines"])), body))
    document.build(story)
    return buffer.getvalue()


def _xml_text(text: str) -> str:
    """Note text as a reportlab paragraph string: control characters that are invalid in XML
    (and would make reportlab's paragraph parser raise) are dropped, then `<`, `>`, and `&`
    are escaped so the text is shown literally, never read as markup."""
    clean = "".join(ch for ch in text if ch >= " " or ch == "\t")
    return escape(clean)


def _note_blocks(note: str) -> list[dict]:
    """Split a note into blocks on blank lines. A block whose every line starts with a bullet
    marker (`-`, `*`, or `•`) becomes a bullet list (markers stripped); any other block is one
    paragraph, its lines joined with spaces."""
    blocks: list[dict] = []
    for chunk in note.replace("\r\n", "\n").split("\n\n"):
        lines = [line.strip() for line in chunk.split("\n") if line.strip()]
        if not lines:
            continue
        if all(line[:1] in "-*•" for line in lines):
            # Drop a marker with no text after it, so a stray "-" never renders an empty item.
            items = [text for line in lines if (text := line[1:].strip())]
            if items:
                blocks.append({"bullets": True, "lines": items})
        else:
            blocks.append({"bullets": False, "lines": lines})
    return blocks
