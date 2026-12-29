"""Opt-in, local OCR via PDFium rasterization and Tesseract. No cloud requests."""
from __future__ import annotations
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

MAX_PIXELS = 12_000_000
MAX_OCR_PAGES = 30

def validate_language(language: str) -> None:
    if not re.fullmatch(r"[a-zA-Z0-9_]+(?:\+[a-zA-Z0-9_]+){0,4}", language):
        raise ValueError("OCR language must be a Tesseract language code, e.g. eng or eng+urd")

def check_ocr_available(language: str = "eng") -> None:
    validate_language(language)
    if not shutil.which("tesseract"):
        raise RuntimeError("Tesseract executable is required for OCR")
    try:
        import pypdfium2
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Install DocTestKit with the [ocr] extra") from exc

def raster_page(path: Path, page_index: int, image_path: Path, *, scale=2.5) -> None:
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(path))
    try:
        page = doc[page_index]
        try:
            width, height = page.get_size()
            if width <= 0 or height <= 0 or width * height * scale**2 > MAX_PIXELS:
                raise ValueError("OCR page exceeds raster size limit")
            bitmap = page.render(scale=scale)
            try:
                image = bitmap.to_pil()
                image.save(image_path, format="PNG")
                image.close()
            finally:
                bitmap.close()
        finally:
            page.close()
    finally:
        doc.close()

def ocr_page(path: Path, page_index: int, language: str = "eng") -> str:
    check_ocr_available(language)
    with tempfile.TemporaryDirectory(prefix="dtk-ocr-") as directory:
        root = Path(directory)
        image = root / "page.png"
        output = root / "text"
        raster_page(path, page_index, image)
        try:
            subprocess.run(["tesseract", str(image), str(output), "-l", language, "--psm", "6"],
                           check=True, timeout=35, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError("Tesseract OCR failed or exceeded timeout") from exc
        text_file = output.with_suffix(".txt")
        if not text_file.is_file() or text_file.stat().st_size > 2_000_000:
            raise ValueError("OCR output missing or oversized")
        return text_file.read_text(encoding="utf-8")
