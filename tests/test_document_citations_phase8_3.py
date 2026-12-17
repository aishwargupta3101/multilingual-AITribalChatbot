from types import SimpleNamespace

from backend.rag.document_citations import (
    build_document_source,
    format_document_excerpt,
    source_location,
)


def test_source_location_uses_only_available_metadata():
    assert source_location({
        "page_number": 3,
        "sheet_name": "Physics",
        "table_name": "Motion Data",
    }) == "Page: 3 | Sheet: Physics | Table: Motion Data"


def test_source_location_does_not_invent_missing_labels():
    assert source_location({"chunk_index": 2}) == ""


def test_excerpt_contains_grounded_location_and_chunk():
    doc = SimpleNamespace(
        page_content="Newton's second law",
        metadata={
            "source": "notes.pdf",
            "page_number": 4,
            "section": "Laws of Motion",
            "chunk_index": 7,
        },
    )
    text = format_document_excerpt(doc)
    assert "Source: notes.pdf" in text
    assert "Page: 4" in text
    assert "Section: Laws of Motion" in text
    assert "Chunk: 7" in text
    assert "Newton's second law" in text


def test_source_record_preserves_structural_metadata():
    doc = SimpleNamespace(
        page_content="data",
        metadata={
            "source": "slides.pptx",
            "slide_number": 6,
            "section": "Results",
        },
    )
    result = build_document_source(doc)
    assert result["source"] == "slides.pptx"
    assert result["slide_number"] == 6
    assert result["section"] == "Results"
    assert "page_number" not in result
