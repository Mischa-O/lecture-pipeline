"""The transcript-slides command: `text` dumps per-slide JSON, `annotate` writes the deck with
notes pages. Failures are one plain line on stderr with a non-zero exit, never a traceback."""

import json
from pathlib import Path

from video_to_transcript import slides_cli


def make_deck(path: Path, slide_texts: list[str]) -> Path:
    """A minimal real PDF with one line of text per page (see test_slides for the twin)."""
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


def test_text_prints_per_slide_json(tmp_path, capsys):
    make_deck(tmp_path / "deck.pdf", ["Remote Attestation", "Sealed Storage"])
    assert slides_cli.main(["text", str(tmp_path / "deck.pdf")]) == 0
    slides = json.loads(capsys.readouterr().out)
    assert [s["slide"] for s in slides] == [1, 2]
    assert "Remote Attestation" in slides[0]["text"]


def test_annotate_writes_the_deck_with_notes_pages(tmp_path, capsys):
    make_deck(tmp_path / "deck.pdf", ["one", "two"])
    notes = tmp_path / "notes.json"
    notes.write_text(json.dumps([{"slide": 1, "notes": "what was said about one"}]), encoding="utf-8")
    assert slides_cli.main(["annotate", str(tmp_path / "deck.pdf"), "--notes", str(notes)]) == 0
    out = tmp_path / "deck.annotated.pdf"
    assert out.exists()
    assert page_count(out) == 3  # slide 1, its notes page, slide 2 (no notes)
    assert "what was said about one" in page_text(out, 1)
    assert "built deck.annotated.pdf" in capsys.readouterr().out


def test_annotate_skips_an_existing_output_then_force_rebuilds(tmp_path, capsys):
    make_deck(tmp_path / "deck.pdf", ["one"])
    notes = tmp_path / "notes.json"
    notes.write_text(json.dumps([{"slide": 1, "notes": "first"}]), encoding="utf-8")
    slides_cli.main(["annotate", str(tmp_path / "deck.pdf"), "--notes", str(notes)])
    (tmp_path / "deck.annotated.pdf").write_bytes(b"STALE")
    capsys.readouterr()

    slides_cli.main(["annotate", str(tmp_path / "deck.pdf"), "--notes", str(notes)])
    assert (tmp_path / "deck.annotated.pdf").read_bytes() == b"STALE"
    assert "skipped" in capsys.readouterr().out

    slides_cli.main(["annotate", str(tmp_path / "deck.pdf"), "--notes", str(notes), "--force"])
    assert (tmp_path / "deck.annotated.pdf").read_bytes() != b"STALE"
    assert "built deck.annotated.pdf" in capsys.readouterr().out


def test_annotate_writes_to_an_explicit_out_path(tmp_path):
    make_deck(tmp_path / "deck.pdf", ["one"])
    notes = tmp_path / "notes.json"
    notes.write_text(json.dumps([{"slide": 1, "notes": "first"}]), encoding="utf-8")
    out = tmp_path / "custom.pdf"
    assert slides_cli.main(["annotate", str(tmp_path / "deck.pdf"), "--notes", str(notes), "--out", str(out)]) == 0
    assert out.exists()


def test_annotate_reports_a_missing_notes_file(tmp_path, capsys):
    make_deck(tmp_path / "deck.pdf", ["one"])
    assert slides_cli.main(["annotate", str(tmp_path / "deck.pdf"), "--notes", str(tmp_path / "absent.json")]) == 1
    assert "no such notes file" in capsys.readouterr().err


def test_annotate_reports_malformed_notes_json(tmp_path, capsys):
    make_deck(tmp_path / "deck.pdf", ["one"])
    notes = tmp_path / "notes.json"
    notes.write_text("{ not json", encoding="utf-8")
    assert slides_cli.main(["annotate", str(tmp_path / "deck.pdf"), "--notes", str(notes)]) == 1
    assert "could not read the notes file" in capsys.readouterr().err


def test_annotate_reports_non_string_notes(tmp_path, capsys):
    make_deck(tmp_path / "deck.pdf", ["one"])
    notes = tmp_path / "notes.json"
    notes.write_text(json.dumps([{"slide": 1, "notes": 123}]), encoding="utf-8")
    assert slides_cli.main(["annotate", str(tmp_path / "deck.pdf"), "--notes", str(notes)]) == 1
    assert "must be a string" in capsys.readouterr().err


def test_annotate_reports_a_non_integer_slide(tmp_path, capsys):
    make_deck(tmp_path / "deck.pdf", ["one"])
    notes = tmp_path / "notes.json"
    # A string, and a float that would silently truncate to slide 1, are both rejected.
    for bad in ("x", 1.9):
        notes.write_text(json.dumps([{"slide": bad, "notes": "n"}]), encoding="utf-8")
        assert slides_cli.main(["annotate", str(tmp_path / "deck.pdf"), "--notes", str(notes)]) == 1
        assert "must be a whole number" in capsys.readouterr().err


def test_annotate_reports_a_slide_number_out_of_range(tmp_path, capsys):
    make_deck(tmp_path / "deck.pdf", ["one", "two"])
    notes = tmp_path / "notes.json"
    notes.write_text(json.dumps([{"slide": 5, "notes": "x"}]), encoding="utf-8")
    assert slides_cli.main(["annotate", str(tmp_path / "deck.pdf"), "--notes", str(notes)]) == 1
    assert "names slide 5" in capsys.readouterr().err


def test_text_reports_a_missing_deck(tmp_path, capsys):
    assert slides_cli.main(["text", str(tmp_path / "absent.pdf")]) == 1
    assert "no such slide deck" in capsys.readouterr().err
