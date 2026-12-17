from backend.document_processing.text_splitter import DocumentSplitter


def test_legacy_split_api_preserves_existing_metadata_contract():
    splitter = DocumentSplitter()
    docs = splitter.split("First paragraph.\\n\\nSecond paragraph.", "notes.pdf")
    assert docs
    assert docs[0].metadata["source"] == "notes.pdf"
    assert docs[0].metadata["chunk"] == 1
    assert "chunk_index" in docs[0].metadata


def test_split_accepts_optional_metadata():
    splitter = DocumentSplitter()
    docs = splitter.split("Page content here.", "scan.pdf", {"page_number": 3})
    assert docs[0].metadata["page_number"] == 3


def test_structured_split_preserves_page_and_section_metadata():
    splitter = DocumentSplitter(chunk_size=40, chunk_overlap=5)
    docs = splitter.split_structured(
        [
            {
                "text": "Introduction content with enough words to make more than one chunk.",
                "metadata": {"page_number": 2, "section": "Introduction"},
            },
            {
                "text": "Methods content is stored separately from the introduction.",
                "metadata": {"page_number": 5, "section": "Methods"},
            },
        ],
        source="research.pdf",
    )
    assert len(docs) >= 2
    assert all(doc.metadata["source"] == "research.pdf" for doc in docs)
    assert {doc.metadata["page_number"] for doc in docs} == {2, 5}
    assert {doc.metadata["section"] for doc in docs} == {"Introduction", "Methods"}


def test_structured_split_skips_empty_sections_and_rejects_bad_input():
    splitter = DocumentSplitter()
    assert splitter.split_structured([{"text": " "}, {"text": "valid"}])
    try:
        splitter.split_structured(["not a mapping"])
    except TypeError:
        pass
    else:
        raise AssertionError("Expected TypeError for invalid section")
