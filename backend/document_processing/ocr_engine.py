"""Optional Tesseract OCR helpers for scanned PDFs and standalone images."""
import os
from functools import lru_cache
from pathlib import Path

def ocr_enabled() -> bool:
    return os.getenv("DOCUMENT_OCR_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}

def ocr_languages() -> str:
    return os.getenv("DOCUMENT_OCR_LANGUAGES", "eng").strip() or "eng"

def ocr_min_text_chars() -> int:
    try:
        return max(0, int(os.getenv("DOCUMENT_OCR_MIN_TEXT_CHARS", "40")))
    except ValueError:
        return 40

def ocr_dpi() -> int:
    try:
        return min(400, max(100, int(os.getenv("DOCUMENT_OCR_DPI", "200"))))
    except ValueError:
        return 200

@lru_cache(maxsize=1)
def _tesseract_modules():
    try:
        import pytesseract
        from PIL import Image
        return pytesseract, Image
    except ImportError as exc:
        raise RuntimeError(
            "OCR dependencies are missing. Install pytesseract and Pillow."
        ) from exc

def image_to_text(image) -> str:
    if not ocr_enabled():
        return ""
    pytesseract, _ = _tesseract_modules()
    try:
        return (pytesseract.image_to_string(image, lang=ocr_languages()) or "").strip()
    except Exception as exc:
        message = str(exc)
        if "tesseract is not installed" in message.lower() or "not found" in message.lower():
            raise RuntimeError(
                "Tesseract OCR executable is not installed or not on PATH. "
                "Install Tesseract OCR and configure DOCUMENT_OCR_LANGUAGES."
            ) from exc
        if "failed loading language" in message.lower() or "traineddata" in message.lower():
            raise RuntimeError(
                f"Tesseract language data '{ocr_languages()}' is unavailable. "
                "Install the matching traineddata or set DOCUMENT_OCR_LANGUAGES=eng."
            ) from exc
        raise RuntimeError(f"OCR failed: {exc}") from exc
