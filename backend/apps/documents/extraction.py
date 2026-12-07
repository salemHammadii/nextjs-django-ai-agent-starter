"""Text extraction: PDF, DOCX and plain text. NO OCR.

Scanned PDFs and images yield an empty text on purpose: OCR is an extension
point (see docs/exercises). The function never raises on a damaged file: it
returns what it can, and the Celery task records the failure.
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".log", ".json"}
W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SEP = chr(10) * 2  # pages are joined by a blank line
MAX_TEXT_CHARS = 2_000_000  # a hard cap keeps the DB row and the search index sane


@dataclass(frozen=True)
class Page:
    """Text of one page. `number` is None when the format has no pages (DOCX, TXT)."""

    number: int | None
    text: str


class UnsupportedFormat(Exception):
    """The file type has no text extractor."""


def _clean(text: str) -> str:
    return re.sub(r"[ \t]+\n", "\n", re.sub(r"\n{3,}", "\n\n", text)).strip()[:MAX_TEXT_CHARS]


def extract_docx(path: Path) -> str:
    """DOCX is a zip of XML: paragraphs are `<w:p>` made of `<w:t>` runs.

    Pure standard library on purpose (no python-docx): a DOCX is simple enough
    to read by hand, and it is a good thing to see how.
    """
    with zipfile.ZipFile(path) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    paragraphs = []
    for paragraph in root.iter(f"{W_NS}p"):
        paragraphs.append("".join(node.text or "" for node in paragraph.iter(f"{W_NS}t")))
    return "\n".join(paragraphs)


def extract_pdf_pages(path: Path) -> list[Page]:
    """One `Page` per PDF page, from the text layer through `pypdf` (a scan gives "")."""
    from pypdf import PdfReader  # imported lazily: only needed for PDFs

    return [Page(number, page.extract_text() or "") for number, page in enumerate(PdfReader(str(path)).pages, start=1)]


def extract_pages(path: Path, filename: str) -> list[Page]:
    """Text of the stored file, page by page (the chunker needs the page numbers).

    Raises `UnsupportedFormat` for types with no extractor.
    """
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        return [Page(page.number, _clean(page.text)) for page in extract_pdf_pages(path)]
    if suffix == ".docx":
        return [Page(None, _clean(extract_docx(path)))]
    if suffix in TEXT_EXTENSIONS:
        return [Page(None, _clean(path.read_bytes().decode("utf-8", errors="replace")))]
    raise UnsupportedFormat(suffix or "no extension")


def extract_text(path: Path, filename: str) -> str:
    """The whole text of the stored file (pages joined); raises `UnsupportedFormat`."""
    pages = extract_pages(path, filename)
    if len(pages) == 1:
        return pages[0].text
    return _clean(SEP.join(page.text for page in pages))
