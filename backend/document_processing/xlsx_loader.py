from pathlib import Path
from openpyxl import load_workbook

class XLSXLoader:
    @staticmethod
    def load(file_path: str) -> str:
        path = Path(file_path)
        workbook = load_workbook(filename=path, read_only=True, data_only=True)
        sections = []
        try:
            for sheet in workbook.worksheets:
                rows = []
                for row in sheet.iter_rows(values_only=True):
                    values = [str(value).strip() if value is not None else "" for value in row]
                    while values and not values[-1]:
                        values.pop()
                    if any(values):
                        rows.append(" | ".join(values))
                if rows:
                    sections.append(f"Sheet: {sheet.title}\n" + "\n".join(rows))
        finally:
            workbook.close()
        return "\n\n".join(sections)
