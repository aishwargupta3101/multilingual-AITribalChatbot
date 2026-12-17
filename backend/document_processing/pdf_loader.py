"""PDF text extraction with optional page-level OCR fallback."""
import logging
from pathlib import Path

from pypdf import PdfReader

logger = logging.getLogger(__name__)

class PDFLoader:
    @staticmethod
    def load(file_path: str) -> str:
        path = Path(file_path)
        reader = PdfReader(str(path))
        pages_text = []
        ocr_pages = 0

        try:
            import fitz
        except ImportError:
            fitz = None

        from backend.document_processing.ocr_engine import (
            image_to_text, ocr_dpi, ocr_enabled, ocr_min_text_chars,
        )

        pdf_document = fitz.open(str(path)) if fitz is not None and ocr_enabled() else None
        try:
            for index, page in enumerate(reader.pages):
                page_text = (page.extract_text() or "").strip()
                if len(page_text) < ocr_min_text_chars() and pdf_document is not None:
                    pixmap = pdf_document[index].get_pixmap(
                        dpi=ocr_dpi(), colorspace=fitz.csRGB, alpha=False
                    )
                    from PIL import Image
                    import io
                    image = Image.open(io.BytesIO(pixmap.tobytes("png")))
                    ocr_text = image_to_text(image)
                    if ocr_text:
                        page_text = ocr_text
                        ocr_pages += 1
                if page_text:
                    pages_text.append(f"[Page {index + 1}]\n{page_text}")
        finally:
            if pdf_document is not None:
                pdf_document.close()

        if ocr_pages:
            logger.info("PDF OCR completed | OCR pages: %s | Total pages: %s", ocr_pages, len(reader.pages))
        return "\n\n".join(pages_text)
