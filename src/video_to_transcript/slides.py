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

import functools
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
    # Every notes page takes the first slide's visible size, so the notes pages are uniform and
    # match a single-format deck (None only for a 0-page deck, where no notes page is rendered).
    notes_size = _page_size(reader.pages[0]) if page_count else None

    writer = PdfWriter()
    for index, source_page in enumerate(reader.pages):
        writer.add_page(source_page)
        note = notes[index].strip()
        if not note:
            continue
        notes_pdf = PdfReader(io.BytesIO(_render_notes_page(index + 1, note, notes_size)))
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


# The notes-page layout: a large sans body so a slide's notes read easily on the slide-sized
# page, with the whole note shown as a bullet list.
_NOTES_BODY_PT = 24
_NOTES_HEADER_PT = 32
_NOTES_MARGIN_PT = 54


def _render_notes_page(slide_number: int, note: str, page_size: tuple[float, float]) -> bytes:
    """One slide's notes as PDF bytes, on a page of `page_size` (the slides' size, so the notes
    pages match the deck): a "Slide N" header, then the note as a bullet list in a large sans
    font. reportlab flows a long note onto further pages of the same size."""
    try:
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.platypus import Paragraph, SimpleDocTemplate
    except ModuleNotFoundError as error:
        raise TranscriptError(_REPORTLAB_HINT) from error
    except ImportError as error:  # installed but won't load, e.g. a broken dependency
        raise TranscriptError(f"reportlab failed to load: {one_line(error)}") from error

    body_font, bold_font = _notes_font()
    # Each bullet is a Paragraph with a hanging "•" drawn in the same font, so the whole page
    # is one typeface (a ListFlowable would draw its bullet glyph in Helvetica).
    body = ParagraphStyle(
        "notes-body", fontName=body_font, fontSize=_NOTES_BODY_PT,
        leading=_NOTES_BODY_PT * 1.35, spaceAfter=_NOTES_BODY_PT * 0.5,
        leftIndent=_NOTES_BODY_PT * 1.4, bulletIndent=0,
        bulletFontName=body_font, bulletFontSize=_NOTES_BODY_PT,
    )
    header = ParagraphStyle(
        "notes-header", fontName=bold_font, fontSize=_NOTES_HEADER_PT,
        leading=_NOTES_HEADER_PT * 1.2, spaceAfter=_NOTES_BODY_PT,
    )

    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=page_size, title=f"Slide {slide_number} notes",
        leftMargin=_NOTES_MARGIN_PT, rightMargin=_NOTES_MARGIN_PT,
        topMargin=_NOTES_MARGIN_PT, bottomMargin=_NOTES_MARGIN_PT,
    )
    story: list[object] = [Paragraph(f"Slide {slide_number}", header)]
    for point in _note_bullets(note):
        story.append(Paragraph(_xml_text(point), body, bulletText="•"))
    try:
        document.build(story)
    except Exception as error:
        raise TranscriptError(
            f"could not lay out the notes page for slide {slide_number} at "
            f"{page_size[0]:.0f}x{page_size[1]:.0f} pt (the slide may be too small): "
            f"{one_line(error)}"
        ) from error
    return buffer.getvalue()


@functools.cache
def _notes_font() -> tuple[str, str]:
    """The (regular, bold) font names for the notes pages: Bitstream Vera Sans, which reportlab
    bundles and which reads close to the HTML viewer's sans font; reportlab's built-in Helvetica
    if the bundled files are missing. `functools.cache` registers and embeds the fonts once.
    Called only after `_render_notes_page` has imported reportlab."""
    import reportlab
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    fonts = Path(reportlab.__file__).parent / "fonts"
    regular, bold = fonts / "Vera.ttf", fonts / "VeraBd.ttf"
    if regular.exists() and bold.exists():
        pdfmetrics.registerFont(TTFont("NotesSans", str(regular)))
        pdfmetrics.registerFont(TTFont("NotesSans-Bold", str(bold)))
        return ("NotesSans", "NotesSans-Bold")
    return ("Helvetica", "Helvetica-Bold")


def _page_size(page) -> tuple[float, float]:
    """A pypdf page's visible size in points as (width, height): its crop box (what a viewer
    displays, falling back to the media box), with width and height swapped for a /Rotate of 90
    or 270 (normalized, so -90 or 450 counts too)."""
    box = page.cropbox
    width, height = float(box.width), float(box.height)
    if page.rotation % 360 in (90, 270):
        width, height = height, width
    return (width, height)


def _xml_text(text: str) -> str:
    """Note text as a reportlab paragraph string: control characters that are invalid in XML
    (and would make reportlab's paragraph parser raise) are dropped, then `<`, `>`, and `&`
    are escaped so the text is shown literally, never read as markup."""
    clean = "".join(ch for ch in text if ch >= " " or ch == "\t")
    return escape(clean)


def _note_bullets(note: str) -> list[str]:
    """The note as bullet points, one per non-empty line, each stripped of a leading `-`, `*`,
    or `•` marker when a space follows it (so a signed value like "-5" is kept) and of
    surrounding whitespace. A line that is only a marker contributes none."""
    bullets: list[str] = []
    for line in note.replace("\r\n", "\n").split("\n"):
        text = line.strip()
        # Strip a leading marker only when a space follows it (or it is the whole line), so
        # content that opens with a sign, like "-5 degrees", keeps it.
        if text[:1] in "-*•" and (len(text) == 1 or text[1:2].isspace()):
            text = text[1:].strip()
        if text:
            bullets.append(text)
    return bullets
