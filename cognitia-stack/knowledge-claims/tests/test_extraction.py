"""Document text extraction."""

from __future__ import annotations

import io

from app.services.extraction import extract_docx_text, extract_text
from docx import Document


def _make_docx(paragraphs: list[str]) -> bytes:
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_extract_docx_text():
    data = _make_docx(["Hello world", "Second paragraph"])
    text = extract_docx_text(data)
    assert "Hello world" in text
    assert "Second paragraph" in text


def test_extract_text_routes_by_extension():
    data = _make_docx(["Routed via extension"])
    assert "Routed via extension" in extract_text(data, "report.docx")
    # Unknown extension returns empty.
    assert extract_text(data, "report.txt") == ""
    # Empty bytes returns empty.
    assert extract_text(b"", "x.docx") == ""
