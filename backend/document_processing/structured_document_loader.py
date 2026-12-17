"""Extract document text into independently traceable structural sections.

This adapter deliberately leaves the existing document_loader API untouched.
It uses the existing loader for PDF text/OCR fallback, and native readers for
DOCX/XLSX/PPTX so page, heading, table, sheet and slide metadata survive.
"""
from pathlib import Path
import re

from backend.document_processing.document_loader import document_loader


class StructuredDocumentLoader:
    @staticmethod
    def _section(text, **metadata):
        value = (text or "").strip()
        if not value:
            return None
        return {"text": value, "metadata": metadata}

    @staticmethod
    def _pdf(file_path):
        # Prefer page-level extraction for accurate citations.
        from pypdf import PdfReader

        sections = []
        try:
            reader = PdfReader(file_path)
            for page_number, page in enumerate(reader.pages, start=1):
                page_text = page.extract_text() or ""
                section = StructuredDocumentLoader._section(
                    page_text, page_number=page_number,
                    section=f"Page {page_number}", document_type="pdf"
                )
                if section:
                    sections.append(section)
        except Exception:
            sections = []

        if sections:
            return sections

        # Reuse the project's existing loader, which may include OCR fallback.
        text = document_loader.load(file_path)
        if not text.strip():
            return []
        # Phase 8.2 OCR loader may emit explicit [Page N] markers.
        parts = re.split(r"(?m)^\[Page\s+(\d+)\]\s*$", text)
        if len(parts) > 1:
            for i in range(1, len(parts), 2):
                page_no = int(parts[i])
                section = StructuredDocumentLoader._section(
                    parts[i + 1], page_number=page_no,
                    section=f"Page {page_no}", document_type="pdf"
                )
                if section:
                    sections.append(section)
            if sections:
                return sections
        section = StructuredDocumentLoader._section(
            text, document_type="pdf"
        )
        return [section] if section else []

    @staticmethod
    def _docx(file_path):
        from docx import Document

        doc = Document(file_path)
        sections = []
        active_heading = "Document"
        paragraph_buffer = []

        def flush():
            if paragraph_buffer:
                section = StructuredDocumentLoader._section(
                    "\n".join(paragraph_buffer),
                    section=active_heading,
                    document_type="docx"
                )
                if section:
                    sections.append(section)
                paragraph_buffer.clear()

        for paragraph in doc.paragraphs:
            value = (paragraph.text or "").strip()
            if not value:
                continue
            style_name = getattr(getattr(paragraph, "style", None), "name", "") or ""
            if style_name.lower().startswith("heading"):
                flush()
                active_heading = value
            else:
                paragraph_buffer.append(value)
        flush()

        for table_index, table in enumerate(doc.tables, start=1):
            rows = []
            for row in table.rows:
                cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                if any(cells):
                    rows.append(" | ".join(cells))
            section = StructuredDocumentLoader._section(
                "\n".join(rows), section=active_heading,
                table_name=f"Table {table_index}", document_type="docx"
            )
            if section:
                sections.append(section)
        return sections

    @staticmethod
    def _xlsx(file_path):
        from openpyxl import load_workbook

        workbook = load_workbook(file_path, read_only=True, data_only=True)
        sections = []
        try:
            for sheet in workbook.worksheets:
                rows = []
                for row_number, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                    values = ["" if value is None else str(value) for value in row]
                    if any(value.strip() for value in values):
                        rows.append(f"Row {row_number}: " + " | ".join(values))
                section = StructuredDocumentLoader._section(
                    "\n".join(rows), sheet_name=sheet.title,
                    section=f"Sheet: {sheet.title}", document_type="xlsx"
                )
                if section:
                    sections.append(section)
        finally:
            workbook.close()
        return sections

    @staticmethod
    def _pptx(file_path):
        from pptx import Presentation

        presentation = Presentation(file_path)
        sections = []
        for slide_number, slide in enumerate(presentation.slides, start=1):
            title = ""
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False):
                    value = (shape.text or "").strip()
                    if not value:
                        continue
                    if getattr(shape, "is_placeholder", False):
                        try:
                            if shape.placeholder_format.type == 1:
                                title = value
                        except Exception:
                            pass
            blocks = []
            if title:
                blocks.append(f"Title: {title}")
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False):
                    value = (shape.text or "").strip()
                    if value and value != title:
                        blocks.append(value)
                if getattr(shape, "has_table", False):
                    for row in shape.table.rows:
                        cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                        if any(cells):
                            blocks.append(" | ".join(cells))
            section = StructuredDocumentLoader._section(
                "\n".join(blocks), slide_number=slide_number,
                section=title or f"Slide {slide_number}",
                document_type="pptx"
            )
            if section:
                sections.append(section)
        return sections

    def load_sections(self, file_path):
        extension = Path(file_path).suffix.lower()
        handlers = {
            ".pdf": self._pdf,
            ".docx": self._docx,
            ".xlsx": self._xlsx,
            ".pptx": self._pptx,
        }
        if extension in handlers:
            return handlers[extension](str(file_path))
        text = document_loader.load(str(file_path))
        section = self._section(text, document_type=extension.lstrip(".") or "text")
        return [section] if section else []


structured_document_loader = StructuredDocumentLoader()
