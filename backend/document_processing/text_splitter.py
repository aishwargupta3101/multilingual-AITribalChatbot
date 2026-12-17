from collections.abc import Mapping, Sequence

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


class DocumentSplitter:
    """Split plain or structured document content without losing source metadata."""

    def __init__(self, chunk_size: int = 800, chunk_overlap: int = 150):
        if chunk_size <= 0:
            raise ValueError("chunk_size must be greater than zero")
        if chunk_overlap < 0 or chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be >= 0 and smaller than chunk_size")

        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\\n\\n", "\\n", ". ", " ", ""],
        )

    @staticmethod
    def _clean_metadata(metadata: Mapping | None) -> dict:
        """Keep scalar metadata values that are safe for FAISS metadata storage."""
        if not metadata:
            return {}
        allowed = (str, int, float, bool)
        return {
            str(key): value
            for key, value in metadata.items()
            if value is not None and isinstance(value, allowed)
        }

    def split(self, text: str, source: str = "Unknown", metadata: Mapping | None = None):
        """Backward-compatible plain-text API used by existing upload callers."""
        base_metadata = {"source": source, **self._clean_metadata(metadata)}
        chunks = self.splitter.split_text(text or "")
        return [
            Document(
                page_content=chunk,
                metadata={**base_metadata, "chunk": index + 1, "chunk_index": index},
            )
            for index, chunk in enumerate(chunks)
        ]

    def split_structured(
        self,
        sections: Sequence[Mapping],
        source: str = "Unknown",
    ) -> list[Document]:
        """Split extracted sections while copying their page/slide/sheet/heading metadata.

        Each section must contain `text`; optional `metadata` is copied to every
        resulting chunk. Sections are processed independently so chunks never
        accidentally cross a page, slide, sheet, or logical section boundary.
        """
        documents = []
        chunk_index = 0

        for section_index, section in enumerate(sections):
            if not isinstance(section, Mapping):
                raise TypeError(f"Section {section_index} must be a mapping")

            text = str(section.get("text") or "").strip()
            if not text:
                continue

            section_metadata = self._clean_metadata(section.get("metadata"))
            section_metadata.setdefault("section_index", section_index + 1)
            section_metadata.setdefault("source", source)

            for local_index, chunk in enumerate(self.splitter.split_text(text)):
                chunk_index += 1
                documents.append(
                    Document(
                        page_content=chunk,
                        metadata={
                            **section_metadata,
                            "chunk": chunk_index,
                            "chunk_index": chunk_index - 1,
                            "section_chunk_index": local_index,
                        },
                    )
                )

        return documents


document_splitter = DocumentSplitter()
