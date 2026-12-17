from docx import Document

class DOCXLoader:
    @staticmethod
    def load(file_path: str) -> str:
        document = Document(file_path)
        parts = []
        for paragraph in document.paragraphs:
            value = paragraph.text.strip()
            if value:
                parts.append(value)
        for table_number, table in enumerate(document.tables, start=1):
            rows = []
            for row in table.rows:
                values = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                if any(values):
                    rows.append(" | ".join(values))
            if rows:
                parts.append(f"Table {table_number}\n" + "\n".join(rows))
        return "\n".join(parts)
