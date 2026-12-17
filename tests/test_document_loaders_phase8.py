from pathlib import Path
from unittest.mock import MagicMock

import pytest

from backend.document_processing.document_loader import DocumentLoader


def test_unsupported_extension_is_rejected(tmp_path):
    path = tmp_path / "sample.csv"
    path.write_text("a,b", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported file type"):
        DocumentLoader.load(str(path))


def test_empty_extraction_is_rejected(monkeypatch, tmp_path):
    path = tmp_path / "empty.txt"
    path.write_text("", encoding="utf-8")
    monkeypatch.setattr(
        "backend.document_processing.document_loader.TXTLoader.load",
        lambda _path: "",
    )
    with pytest.raises(ValueError, match="No readable text"):
        DocumentLoader.load(str(path))


def test_xlsx_loader_extracts_sheet_and_rows(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    from backend.document_processing.xlsx_loader import XLSXLoader
    path = tmp_path / "sample.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Marks"
    sheet.append(["Name", "Score"])
    sheet.append(["Asha", 95])
    workbook.save(path)
    result = XLSXLoader.load(str(path))
    assert "Sheet: Marks" in result
    assert "Asha | 95" in result


def test_pptx_loader_extracts_slide_text(tmp_path):
    pptx = pytest.importorskip("pptx")
    from backend.document_processing.pptx_loader import PPTXLoader
    path = tmp_path / "sample.pptx"
    presentation = pptx.Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[5])
    box = slide.shapes.add_textbox(0, 0, 3000000, 500000)
    box.text = "Phase 8 document intelligence"
    presentation.save(path)
    result = PPTXLoader.load(str(path))
    assert "Slide 1" in result
    assert "Phase 8 document intelligence" in result
