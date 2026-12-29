"""Load a bounded, relocatable test suite; prevent paths escaping its directory."""
from __future__ import annotations
from pathlib import Path
from pypdf import PdfReader
from .models import Suite, DocumentSpec, DocumentInput

MAX_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_PDF_BYTES = 25 * 1024 * 1024
MAX_PAGES = 300
MAX_TEXT_CHARS = 2_000_000

def load_suite(path: str | Path) -> Suite:
    path = Path(path)
    if path.stat().st_size > MAX_MANIFEST_BYTES:
        raise ValueError("manifest exceeds 2 MiB")
    return Suite.model_validate_json(path.read_text(encoding="utf-8"))

def resolve_document(root: Path, relative: str) -> Path:
    # Disallow alternate separators, drive syntax and absolute paths on all OSes.
    p = Path(relative)
    if p.is_absolute() or "\\" in relative or ":" in relative or ".." in p.parts:
        raise ValueError("document path must be a relative path inside the suite")
    absolute = (root / p).resolve()
    if not absolute.is_relative_to(root.resolve()) or absolute.suffix.lower() != ".pdf":
        raise ValueError("document path escapes suite or is not a PDF")
    if not absolute.is_file():
        raise ValueError("document file missing")
    return absolute

def read_document(root: Path, spec: DocumentSpec, *, ocr: bool = False, ocr_language: str = "eng") -> DocumentInput:
    path = resolve_document(root, spec.path)
    if path.stat().st_size > MAX_PDF_BYTES:
        raise ValueError("PDF exceeds 25 MiB")
    with path.open("rb") as f:
        reader = PdfReader(f, strict=False)
        if reader.is_encrypted:
            raise ValueError("encrypted PDFs are not supported")
        if len(reader.pages) > MAX_PAGES:
            raise ValueError("PDF exceeds 300 pages")
        pages = []
        methods = []
        ocr_count = 0
        size = 0
        for index, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            method = "text"
            if not text.strip() and ocr:
                from .ocr import MAX_OCR_PAGES, ocr_page
                ocr_count += 1
                if ocr_count > MAX_OCR_PAGES:
                    raise ValueError("OCR exceeds 30 pages per document")
                text = ocr_page(path, index, ocr_language)
                method = "ocr"
            methods.append(method)
            size += len(text)
            if size > MAX_TEXT_CHARS:
                raise ValueError("extracted text exceeds limit")
            pages.append(text)
    return DocumentInput(spec.id, path, tuple(pages), tuple(methods))
