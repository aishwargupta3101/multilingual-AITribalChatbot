"""Source labels and metadata helpers for uploaded-document RAG."""
from typing import Any, Mapping

_LOCATION_FIELDS = (
    ("page_number", "Page"),
    ("slide_number", "Slide"),
    ("sheet_name", "Sheet"),
    ("section", "Section"),
    ("subsection", "Subsection"),
    ("table_name", "Table"),
)


def source_location(metadata: Mapping[str, Any] | None) -> str:
    metadata = metadata or {}
    parts = []
    for key, label in _LOCATION_FIELDS:
        value = metadata.get(key)
        if value not in (None, ""):
            parts.append(f"{label}: {value}")
    return " | ".join(parts)


def format_document_excerpt(document: Any) -> str:
    metadata = getattr(document, "metadata", {}) or {}
    source = metadata.get("source") or "Uploaded document"
    location = source_location(metadata)
    chunk = metadata.get("chunk_index", metadata.get("chunk"))
    labels = [f"Source: {source}"]
    if location:
        labels.append(location)
    if chunk not in (None, ""):
        labels.append(f"Chunk: {chunk}")
    return f"[{' | '.join(labels)}]\n{getattr(document, 'page_content', '')}"


def build_document_source(document: Any) -> dict:
    metadata = getattr(document, "metadata", {}) or {}
    record = {
        "source": metadata.get("source") or "UPLOADED_DOCUMENT",
        "chunk": metadata.get("chunk_index", metadata.get("chunk", "Unknown")),
        "category": metadata.get("category", "Unknown"),
    }
    for key, _ in _LOCATION_FIELDS:
        value = metadata.get(key)
        if value not in (None, ""):
            record[key] = value
    return record
