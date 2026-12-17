from pathlib import Path
from unittest.mock import patch
import pytest

from backend.document_processing.document_loader import DocumentLoader
from backend.document_processing.image_loader import ImageLoader
from backend.document_processing.ocr_engine import ocr_dpi, ocr_min_text_chars

def test_document_loader_routes_image_extensions():
    assert ".png" in DocumentLoader.SUPPORTED_EXTENSIONS
    assert ".jpeg" in DocumentLoader.SUPPORTED_EXTENSIONS
    assert ".tiff" in DocumentLoader.SUPPORTED_EXTENSIONS

def test_ocr_numeric_settings_are_bounded(monkeypatch):
    monkeypatch.setenv("DOCUMENT_OCR_DPI", "999")
    monkeypatch.setenv("DOCUMENT_OCR_MIN_TEXT_CHARS", "-2")
    assert ocr_dpi() == 400
    assert ocr_min_text_chars() == 0

def test_image_loader_rejects_unknown_extension(tmp_path):
    path = tmp_path / "sample.gif"
    path.write_bytes(b"not an image")
    with pytest.raises(ValueError, match="Unsupported image type"):
        ImageLoader.load(str(path))

def test_image_loader_reports_ocr_disabled(tmp_path, monkeypatch):
    path = tmp_path / "sample.png"
    path.write_bytes(b"placeholder")
    monkeypatch.setenv("DOCUMENT_OCR_ENABLED", "false")
    with patch("PIL.Image.open", side_effect=AssertionError("must not open")):
        with pytest.raises(RuntimeError, match="OCR is disabled"):
            ImageLoader.load(str(path))
