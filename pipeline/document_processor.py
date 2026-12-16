"""Document and text paragraph processing (no keyframes extracted for text/docs)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any


def clean_text_input(raw_text: str) -> tuple[str, dict[str, Any]]:
    """Normalize pasted text paragraphs and compute basic text statistics."""
    cleaned = re.sub(r"\r\n?", "\n", raw_text or "").strip()
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    if not cleaned:
        raise ValueError("Text input is empty. Please enter one or more paragraphs.")

    words = cleaned.split()
    paragraphs = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
    meta = {
        "word_count": len(words),
        "char_count": len(cleaned),
        "paragraph_count": len(paragraphs),
    }
    return cleaned, meta


def extract_text_from_file(file_path: Path) -> tuple[str, dict[str, Any]]:
    """Extract text from PDF, DOCX, TXT, or MD files."""
    suffix = file_path.suffix.lower()

    if suffix == ".pdf":
        text, pages = _read_pdf(file_path)
        cleaned, meta = clean_text_input(text)
        meta["pages"] = pages
        meta["file_type"] = "PDF"
        return cleaned, meta

    if suffix == ".docx":
        text, paragraphs_count = _read_docx(file_path)
        cleaned, meta = clean_text_input(text)
        meta["docx_paragraphs"] = paragraphs_count
        meta["file_type"] = "DOCX"
        return cleaned, meta

    if suffix in {".txt", ".md"}:
        raw = file_path.read_text(encoding="utf-8", errors="replace")
        cleaned, meta = clean_text_input(raw)
        meta["file_type"] = suffix.lstrip(".").upper()
        return cleaned, meta

    raise ValueError(f"Unsupported document format: {suffix}. Use PDF, DOCX, TXT, or MD.")


def _read_pdf(file_path: Path) -> tuple[str, int]:
    """Read text from a PDF using pypdf or PyPDF2."""
    reader_cls = None
    try:
        from pypdf import PdfReader

        reader_cls = PdfReader
    except ImportError:
        try:
            from PyPDF2 import PdfReader

            reader_cls = PdfReader
        except ImportError as exc:
            raise RuntimeError(
                "PDF support requires `pypdf`. Run `pip install -r requirements.txt`."
            ) from exc

    reader = reader_cls(str(file_path))
    pages_text: list[str] = []
    for page in reader.pages:
        page_str = (page.extract_text() or "").strip()
        if page_str:
            pages_text.append(page_str)

    if not pages_text:
        raise ValueError(
            "No selectable text could be extracted from this PDF (it may be scanned images)."
        )
    return "\n\n".join(pages_text), len(reader.pages)


def _read_docx(file_path: Path) -> tuple[str, int]:
    """Read text from a DOCX file using python-docx."""
    try:
        import docx
    except ImportError as exc:
        raise RuntimeError(
            "DOCX support requires `python-docx`. Run `pip install -r requirements.txt`."
        ) from exc

    document = docx.Document(str(file_path))
    parts: list[str] = [p.text.strip() for p in document.paragraphs if p.text.strip()]

    for table in document.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if row_cells:
                parts.append(" | ".join(row_cells))

    if not parts:
        raise ValueError("No text content found in the DOCX file.")
    return "\n\n".join(parts), len(document.paragraphs)
