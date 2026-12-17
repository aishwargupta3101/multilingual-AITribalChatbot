from pathlib import Path
from pptx import Presentation

class PPTXLoader:
    @staticmethod
    def load(file_path: str) -> str:
        presentation = Presentation(str(Path(file_path)))
        slides = []
        for number, slide in enumerate(presentation.slides, start=1):
            parts = []
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False):
                    value = shape.text.strip()
                    if value:
                        parts.append(value)
                if getattr(shape, "has_table", False):
                    for row in shape.table.rows:
                        values = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                        if any(values):
                            parts.append(" | ".join(values))
            if parts:
                slides.append(f"Slide {number}\n" + "\n".join(parts))
        return "\n\n".join(slides)
