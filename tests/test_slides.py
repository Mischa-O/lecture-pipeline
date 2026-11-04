"""The slide-deck layer: reading per-slide text and writing the annotated deck (every slide
kept, a notes page inserted after a slide that has notes). Built on small real PDFs so the
pypdf/reportlab round-trip is exercised, not mocked."""

from pathlib import Path

import pytest

from video_to_transcript.errors import TranscriptError
from video_to_transcript.slides import (
    _note_bullets,
    read_slide_texts,
    slide_count,
    write_annotated_pdf,
)


def make_deck(path: Path, slide_texts: list[str], pagesize: tuple[float, float] | None = None) -> Path:
    """A minimal real PDF with one line of text per page, so extract_text has something to
    return and the page count is known. `pagesize` defaults to A4; pass one to make a deck of
    a given size and orientation."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    size = pagesize or A4
    pdf = canvas.Canvas(str(path), pagesize=size)
    for text in slide_texts:
        pdf.drawString(40, size[1] - 40, text)
        pdf.showPage()
    pdf.save()
    return path


def page_count(path: Path) -> int:
    from pypdf import PdfReader

    return len(PdfReader(str(path)).pages)


def page_text(path: Path, index: int) -> str:
    from pypdf import PdfReader

    return " ".join((PdfReader(str(path)).pages[index].extract_text() or "").split())


def page_size(path: Path, index: int) -> tuple[int, int]:
    from pypdf import PdfReader

    box = PdfReader(str(path)).pages[index].mediabox
    return (round(float(box.width)), round(float(box.height)))


def visible_size(path: Path, index: int) -> tuple[int, int]:
    """The page's on-screen size, swapping width/height for a 90/270 rotation — what the
    reader sees, as opposed to the raw mediabox `page_size` returns."""
    from pypdf import PdfReader

    page = PdfReader(str(path)).pages[index]
    width, height = round(float(page.mediabox.width)), round(float(page.mediabox.height))
    return (height, width) if page.rotation % 360 in (90, 270) else (width, height)


def page_fonts(path: Path, index: int) -> list[str]:
    """Every `/BaseFont` name referenced on a page, Type0 descendants included, so a test can
    tell which font the notes were rendered in."""
    from pypdf import PdfReader

    names: list[str] = []
    fonts = PdfReader(str(path)).pages[index].get("/Resources", {}).get("/Font", {})
    for ref in fonts.values():
        font = ref.get_object()
        if "/BaseFont" in font:
            names.append(str(font["/BaseFont"]))
        for descendant in font.get("/DescendantFonts", []):
            child = descendant.get_object()
            if "/BaseFont" in child:
                names.append(str(child["/BaseFont"]))
    return names


def test_read_slide_texts_returns_one_string_per_slide(tmp_path):
    deck = make_deck(tmp_path / "deck.pdf", ["Remote Attestation", "Sealed Storage"])
    texts = read_slide_texts(deck)
    assert len(texts) == 2
    assert "Remote Attestation" in texts[0]
    assert "Sealed Storage" in texts[1]


def test_slide_count_is_the_page_count(tmp_path):
    deck = make_deck(tmp_path / "deck.pdf", ["a", "b", "c"])
    assert slide_count(deck) == 3


def test_missing_deck_fails_with_one_plain_line(tmp_path):
    with pytest.raises(TranscriptError, match="no such slide deck"):
        read_slide_texts(tmp_path / "absent.pdf")


def test_not_a_pdf_fails_with_one_plain_line(tmp_path):
    bad = tmp_path / "deck.pdf"
    bad.write_bytes(b"this is not a pdf")
    with pytest.raises(TranscriptError, match="could not read"):
        read_slide_texts(bad)


def test_annotated_pdf_inserts_a_notes_page_only_where_there_are_notes(tmp_path):
    deck = make_deck(tmp_path / "deck.pdf", ["Slide one body", "Slide two body"])
    out = write_annotated_pdf(deck, ["The lecturer explained the first slide.", ""])
    assert out == tmp_path / "deck.annotated.pdf"
    # slide 1, its notes page, slide 2 (no notes) -> three pages.
    assert page_count(out) == 3
    assert "Slide one body" in page_text(out, 0)
    assert "Slide 1" in page_text(out, 1) and "lecturer explained" in page_text(out, 1)
    assert "Slide two body" in page_text(out, 2)


def test_annotated_pdf_renders_notes_as_bullets(tmp_path):
    # Each line of the note becomes one bullet, with a leading marker stripped (not carried
    # through as part of the text).
    deck = make_deck(tmp_path / "deck.pdf", ["x"])
    out = write_annotated_pdf(deck, ["first point\n- second point\nthird point"])
    text = page_text(out, 1)
    assert "first point" in text and "second point" in text and "third point" in text
    assert "- second point" not in text


@pytest.mark.parametrize(
    "note, expected",
    [
        ("first\n- second\n* third\n• fourth", ["first", "second", "third", "fourth"]),
        ("-", []),
        ("", []),
        ("   \n\t ", []),
        ("a\n\n- b", ["a", "b"]),  # a blank line between points is dropped
        ("- 5 degrees", ["5 degrees"]),  # marker + space is stripped
        ("-5 degrees", ["-5 degrees"]),  # a sign with no following space is kept
    ],
)
def test_note_bullets(note, expected):
    assert _note_bullets(note) == expected


def test_notes_pages_match_the_slide_size(tmp_path):
    # Notes pages take the slides' own size and orientation (here a landscape deck), so the
    # annotated PDF is one uniform format — every page the same size.
    landscape = (720.0, 405.0)
    deck = make_deck(tmp_path / "deck.pdf", ["a", "b"], pagesize=landscape)
    out = write_annotated_pdf(deck, ["note one", "note two"])
    assert page_count(out) == 4  # 2 slides + 2 notes pages
    assert all(page_size(out, i) == (720, 405) for i in range(4))


def test_every_notes_page_including_overflow_matches_the_slide_size(tmp_path):
    # A long note flows onto several notes pages; every one of them takes the slide's size,
    # not just the first.
    deck = make_deck(tmp_path / "deck.pdf", ["a"], pagesize=(720.0, 405.0))
    long_note = "\n".join(f"point {i} with a few words to fill the line" for i in range(60))
    out = write_annotated_pdf(deck, [long_note])
    assert page_count(out) > 2  # the slide plus more than one notes page
    assert all(page_size(out, i) == (720, 405) for i in range(page_count(out)))


def test_notes_pages_match_a_rotated_slides_visible_size(tmp_path):
    # A slide stored as a 720x405 page but rotated 90 shows as 405x720 portrait; the notes
    # page must take that visible size, not the raw mediabox. Guards the rotation handling.
    from pypdf import PdfReader, PdfWriter

    base = make_deck(tmp_path / "base.pdf", ["a", "b"], pagesize=(720.0, 405.0))
    reader, writer = PdfReader(str(base)), PdfWriter()
    for page in reader.pages:
        page.rotate(90)
        writer.add_page(page)
    deck = tmp_path / "rotated.pdf"
    with open(deck, "wb") as handle:
        writer.write(handle)

    out = write_annotated_pdf(deck, ["note one", "note two"])
    assert page_count(out) == 4
    assert all(visible_size(out, i) == (405, 720) for i in range(4))


def test_notes_use_the_bundled_sans_font(tmp_path):
    # The notes render in Bitstream Vera Sans (bundled with reportlab) — bold for the header,
    # roman for the body and bullets — not the Helvetica fallback. (reportlab also declares an
    # unused Helvetica canvas default, so the check is that Vera is embedded and drawn, both
    # weights, not the absence of Helvetica.)
    deck = make_deck(tmp_path / "deck.pdf", ["x"])
    out = write_annotated_pdf(deck, ["a bullet point"])
    joined = " ".join(page_fonts(out, 1))
    assert "BitstreamVeraSans-Roman" in joined, joined  # the body and the bullets
    assert "BitstreamVeraSans-Bold" in joined, joined   # the "Slide N" header


def test_annotated_pdf_escapes_markup_in_notes(tmp_path):
    # A stray angle bracket or ampersand must not break reportlab's paragraph markup, in a
    # paragraph or in a bullet (each goes through a different render path).
    deck = make_deck(tmp_path / "deck.pdf", ["x"])
    out = write_annotated_pdf(deck, ["Compare a < b & c > d in the proof.\n\n- and a < b bullet"])
    text = page_text(out, 1)
    assert "a < b & c > d" in text
    assert "a < b bullet" in text


def test_annotated_pdf_rejects_a_note_count_that_is_not_one_per_slide(tmp_path):
    deck = make_deck(tmp_path / "deck.pdf", ["a", "b"])
    with pytest.raises(TranscriptError, match="2 slide.* but 1 note"):
        write_annotated_pdf(deck, ["only one"])


def test_annotated_pdf_rejects_more_notes_than_slides(tmp_path):
    deck = make_deck(tmp_path / "deck.pdf", ["a"])
    with pytest.raises(TranscriptError, match="1 slide.* but 2 note"):
        write_annotated_pdf(deck, ["one", "two"])


def test_annotated_pdf_skips_a_whitespace_only_note(tmp_path):
    # A note that is only whitespace gets no page, same as an empty note.
    deck = make_deck(tmp_path / "deck.pdf", ["a", "b"])
    out = write_annotated_pdf(deck, ["   \n\t ", ""])
    assert page_count(out) == 2


def test_annotated_pdf_handles_a_marker_only_note_without_error(tmp_path):
    # A note that is only a bullet marker must not render an empty paragraph or raise; it
    # yields a header-only notes page, so the deck still assembles.
    deck = make_deck(tmp_path / "deck.pdf", ["a"])
    out = write_annotated_pdf(deck, ["-"])
    assert page_count(out) == 2
    assert "Slide 1" in page_text(out, 1)


def test_annotated_pdf_refuses_a_symlinked_output(tmp_path):
    deck = make_deck(tmp_path / "deck.pdf", ["a"])
    (tmp_path / "outside.pdf").write_bytes(b"original")
    link = tmp_path / "deck.annotated.pdf"
    link.symlink_to(tmp_path / "outside.pdf")
    with pytest.raises(ValueError, match="symlink"):
        write_annotated_pdf(deck, ["notes"], link)
    assert (tmp_path / "outside.pdf").read_bytes() == b"original"
