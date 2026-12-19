"""Read a PDF page by page, using OCR only for pages that have no text layer."""
import io
import logging
import shutil
from dataclasses import dataclass
from functools import lru_cache

import pymupdf

logger = logging.getLogger(__name__)

MIN_TEXT_CHARS = 40
OCR_DPI = 200


@dataclass(frozen=True)
class Page:
    number: int
    text: str
    ocr: bool


def extract_pages(path):
    pages = []
    with pymupdf.open(path) as pdf:
        for number, page in enumerate(pdf, start=1):
            text = page.get_text("text").strip()
            used_ocr = False
            if len(text) < MIN_TEXT_CHARS:
                recognised = _ocr(page).strip()
                if len(recognised) > len(text):
                    text, used_ocr = recognised, True
            pages.append(Page(number, text, used_ocr))
    return pages


@lru_cache(maxsize=1)
def _engine():
    """Tesseract when its binary is installed, otherwise RapidOCR."""
    if shutil.which("tesseract"):
        try:
            import pytesseract

            return "tesseract", pytesseract
        except ImportError:
            logger.warning("tesseract is installed but pytesseract is not; using RapidOCR")
    from rapidocr_onnxruntime import RapidOCR

    return "rapidocr", RapidOCR()


def _ocr(page):
    png = page.get_pixmap(dpi=OCR_DPI).tobytes("png")
    name, engine = _engine()
    if name == "tesseract":
        from PIL import Image

        return engine.image_to_string(Image.open(io.BytesIO(png)))
    lines, _ = engine(png)
    return "\n".join(line[1] for line in lines or [])
