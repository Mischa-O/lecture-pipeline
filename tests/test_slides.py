"""The slide-deck layer: reading per-slide text and writing the annotated deck (every slide
kept, a notes page inserted after a slide that has notes). Built on small real PDFs so the
pypdf/reportlab round-trip is exercised, not mocked."""

from pathlib import Path

import pytest

from video_to_transcript.errors import TranscriptError
from video_to_transcript.slides import (
    read_slide_texts,
    slide_count,
    write_annotated_pdf,
)


def make_deck(path: Path, slide_texts: list[str]) -> Path:
    """A minimal real PDF with one line of text per page, so extract_text has something to
    return and the page count is known."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    pdf = canvas.Canvas(str(path), pagesize=A4)
    for text in slide_texts:
        pdf.drawString(72, 760, text)
        pdf.showPage()
    pdf.save()
    return path


def page_count(path: Path) -> int:
    from pypdf import PdfReader

    return len(PdfReader(str(path)).pages)


def page_text(path: Path, index: int) -> str:
    from pypdf import PdfReader

    return " ".join((PdfReader(str(path)).pages[index].extract_text() or "").split())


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


def test_annotated_pdf_renders_bullets_and_paragraphs(tmp_path):
    deck = make_deck(tmp_path / "deck.pdf", ["x"])
    note = "A short intro paragraph.\n\n- first point\n- second point"
    out = write_annotated_pdf(deck, [note])
    text = page_text(out, 1)
    assert "short intro paragraph" in text
    assert "first point" in text and "second point" in text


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
