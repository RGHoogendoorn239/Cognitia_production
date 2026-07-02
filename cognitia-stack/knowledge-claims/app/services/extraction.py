"""Text extraction from uploaded PDF / DOCX bytes.

Ported from the original ``backend/core.py`` (``extract_pdf_text`` /
``extract_docx_text`` / ``extract_upload_text``). The Streamlit ``UploadedFile``
object is replaced by a plain ``(bytes, filename)`` interface so the service has
no UI coupling.
"""

from __future__ import annotations

import os
import tempfile

from pypdf import PdfReader

try:
    from docx import Document
except Exception:  # pragma: no cover - optional dependency guard
    Document = None  # type: ignore[assignment,misc]


def extract_pdf_text(path: str) -> str:
    reader = PdfReader(path)
    pages = []
    for page in reader.pages:
        text = page.extract_text() or ""
        pages.append(text)
    return "\n".join(pages)


def extract_docx_text(file_bytes: bytes) -> str:
    if Document is None:
        raise RuntimeError("python-docx is not installed. Run: python -m pip install python-docx")
    from io import BytesIO

    doc = Document(BytesIO(file_bytes))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    return "\n".join(paragraphs)


def extract_text(file_bytes: bytes, filename: str) -> str:
    """Extract text from PDF or DOCX bytes based on the filename extension."""
    if not file_bytes:
        return ""
    name = (filename or "").lower()
    if name.endswith(".pdf"):
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(file_bytes)
            tmp.flush()
            tmp_path = tmp.name
        try:
            return extract_pdf_text(tmp_path)
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    if name.endswith(".docx"):
        return extract_docx_text(file_bytes)
    return ""
