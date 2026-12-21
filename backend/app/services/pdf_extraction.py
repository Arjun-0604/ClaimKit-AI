"""PDF + image text extraction (PyMuPDF for PDFs; OCR provider for scans and images)."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

import pymupdf  # PyMuPDF

from app.providers import get_ai, get_ocr
from app.providers.ocr_tesseract import preprocess_image

log = logging.getLogger(__name__)

MIN_TEXT_CHARS_PER_PAGE = 20  # below this a PDF page is treated as scanned


def _ocr_image_bytes(image_bytes: bytes, mime_type: str) -> str:
    """Prefer Gemini Vision (handles skew, glare, low light, chat bubbles); fall back to Tesseract OCR."""
    ai = get_ai()
    if ai.available():
        vision_bytes, vision_mime = preprocess_image(image_bytes, for_vision=True)
        text = ai.describe_image(vision_bytes, vision_mime)
        if len(text.strip()) >= MIN_TEXT_CHARS_PER_PAGE:
            return text.strip()
        if text.strip():
            # Keep short Gemini text if Tesseract is unavailable or produces nothing better.
            ocr = get_ocr()
            fallback = ocr.image_to_text(image_bytes) if ocr.available() else ""
            return fallback.strip() if len(fallback.strip()) > len(text.strip()) else text.strip()
    ocr = get_ocr()
    return ocr.image_to_text(image_bytes).strip() if ocr.available() else ""


@dataclass
class ExtractedText:
    pages: list[str] = field(default_factory=list)
    source: str = "none"  # pdf_text | ocr | none
    warnings: list[str] = field(default_factory=list)

    @property
    def has_text(self) -> bool:
        return any(len(p.strip()) >= MIN_TEXT_CHARS_PER_PAGE for p in self.pages)


def extract_pdf(data: bytes) -> ExtractedText:
    out = ExtractedText()
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # noqa: BLE001
        out.warnings.append(f"Could not open PDF: {exc}")
        return out
    if doc.needs_pass:
        out.warnings.append("PDF is password protected")
        return out
    used_ocr = False
    for page in doc:
        text = page.get_text("text").strip()
        if len(text) < MIN_TEXT_CHARS_PER_PAGE:
            # Scanned page: render and run Vision-first OCR with Tesseract fallback.
            pix = page.get_pixmap(dpi=200)
            ocr_text = _ocr_image_bytes(pix.tobytes("png"), "image/png")
            if ocr_text:
                text, used_ocr = ocr_text, True
        out.pages.append(text)
    out.source = "ocr" if used_ocr else ("pdf_text" if out.has_text else "none")
    if not out.has_text:
        out.warnings.append("No readable text found. Install Tesseract, set a Gemini key, or paste the text manually.")
    return out


def extract_image(data: bytes, mime_type: str) -> ExtractedText:
    out = ExtractedText()
    text = _ocr_image_bytes(data, mime_type)
    out.source = "ocr" if text else "none"
    out.pages = [text]
    if not text:
        out.warnings.append("No OCR engine available for this image. Set a Gemini key, install Tesseract, or enter the text manually.")
    return out


def extract_text(data: bytes, ext: str) -> ExtractedText:
    if ext == ".pdf":
        return extract_pdf(data)
    mime = "image/png" if ext == ".png" else "image/jpeg"
    return extract_image(data, mime)
