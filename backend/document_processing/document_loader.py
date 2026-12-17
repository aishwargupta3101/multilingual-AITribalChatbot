from pathlib import Path
from backend.document_processing.text_cleaner import text_cleaner
from backend.document_processing.pdf_loader import PDFLoader
from backend.document_processing.docx_loader import DOCXLoader
from backend.document_processing.txt_loader import TXTLoader
from backend.document_processing.xlsx_loader import XLSXLoader
from backend.document_processing.pptx_loader import PPTXLoader
from backend.document_processing.image_loader import ImageLoader

class DocumentLoader:
    SUPPORTED_EXTENSIONS = {
        ".pdf", ".docx", ".txt", ".xlsx", ".pptx",
        ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp",
    }

    @staticmethod
    def _extract(file_path: str) -> str:
        extension = Path(file_path).suffix.lower()
        loaders = {
            ".pdf": PDFLoader,
            ".docx": DOCXLoader,
            ".txt": TXTLoader,
            ".xlsx": XLSXLoader,
            ".pptx": PPTXLoader,
            ".png": ImageLoader,
            ".jpg": ImageLoader,
            ".jpeg": ImageLoader,
            ".tif": ImageLoader,
            ".tiff": ImageLoader,
            ".bmp": ImageLoader,
            ".webp": ImageLoader,
        }
        loader = loaders.get(extension)
        if loader is None:
            raise ValueError(f"Unsupported file type: {extension}")
        text = loader.load(file_path)
        if not isinstance(text, str) or not text.strip():
            raise ValueError("No readable text found in the document.")
        return text

    @staticmethod
    def load_preserving_structure(file_path: str) -> str:
        return DocumentLoader._extract(file_path).strip()

    @staticmethod
    def load(file_path: str) -> str:
        return text_cleaner.clean(DocumentLoader._extract(file_path))

document_loader = DocumentLoader()
