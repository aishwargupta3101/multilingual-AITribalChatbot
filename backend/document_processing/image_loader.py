"""Extract text from common image formats using optional Tesseract OCR."""
from pathlib import Path

class ImageLoader:
    SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}

    @staticmethod
    def load(file_path: str) -> str:
        path = Path(file_path)
        if path.suffix.lower() not in ImageLoader.SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported image type: {path.suffix.lower()}")
        try:
            from PIL import Image, ImageOps
        except ImportError as exc:
            raise RuntimeError("Image OCR dependencies are missing. Install Pillow and pytesseract.") from exc

        from backend.document_processing.ocr_engine import image_to_text, ocr_enabled
        if not ocr_enabled():
            raise RuntimeError("Image OCR is disabled. Set DOCUMENT_OCR_ENABLED=true to enable it.")
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            text = image_to_text(image)
        if not text.strip():
            raise ValueError("No readable text found in the image.")
        return text.strip()
