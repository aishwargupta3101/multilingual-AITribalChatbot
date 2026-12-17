from backend.document_processing.structured_document_loader import StructuredDocumentLoader


def test_structured_loader_rejects_unknown_format_with_fallback(monkeypatch, tmp_path):
    loader = StructuredDocumentLoader()
    target = tmp_path / "sample.txt"
    target.write_text("First paragraph.\nSecond paragraph.", encoding="utf-8")
    sections = loader.load_sections(str(target))
    assert sections
    assert sections[0]["text"].startswith("First paragraph")
    assert sections[0]["metadata"]["document_type"] == "txt"


def test_docx_loader_preserves_heading_and_table(tmp_path):
    from docx import Document

    path = tmp_path / "sample.docx"
    doc = Document()
    doc.add_heading("Chapter One", level=1)
    doc.add_paragraph("Introduction text.")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Name"
    table.rows[0].cells[1].text = "Value"
    doc.save(path)

    sections = StructuredDocumentLoader._docx(str(path))
    assert any(s["metadata"].get("section") == "Chapter One" for s in sections)
    assert any(s["metadata"].get("table_name") == "Table 1" for s in sections)


def test_xlsx_loader_preserves_sheet_and_row_metadata(tmp_path):
    from openpyxl import Workbook

    path = tmp_path / "sample.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Sales"
    sheet.append(["Product", "Amount"])
    sheet.append(["Rice", 120])
    workbook.save(path)
    workbook.close()

    sections = StructuredDocumentLoader._xlsx(str(path))
    assert len(sections) == 1
    assert sections[0]["metadata"]["sheet_name"] == "Sales"
    assert "Row 2: Rice | 120" in sections[0]["text"]


def test_pptx_loader_preserves_slide_number_and_title(tmp_path):
    from pptx import Presentation
    from pptx.util import Inches

    path = tmp_path / "sample.pptx"
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[5])
    slide.shapes.title.text = "Project Overview"
    textbox = slide.shapes.add_textbox(Inches(1), Inches(2), Inches(5), Inches(1))
    textbox.text = "System architecture"
    presentation.save(path)

    sections = StructuredDocumentLoader._pptx(str(path))
    assert sections[0]["metadata"]["slide_number"] == 1
    assert sections[0]["metadata"]["section"] == "Project Overview"
    assert "System architecture" in sections[0]["text"]
