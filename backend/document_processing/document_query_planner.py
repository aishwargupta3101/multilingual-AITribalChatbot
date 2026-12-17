"""Deterministic planning helpers for multi-part document questions."""
import re

_BROAD_CUES = (
    "entire document", "whole document", "summarize the document",
    "summarise the document", "all topics", "explain everything",
    "all chapters", "every chapter", "all questions", "every question",
    "each question", "complete document", "full document",
)
_MULTI_SPLIT = re.compile(r"(?:\?\s+|;\s+|\n+|(?<=[.!?])\s+(?=(?:\d+[.)]|[-*]\s)))")


def is_broad_document_request(question: str) -> bool:
    value = (question or "").lower()
    return any(cue in value for cue in _BROAD_CUES)


def split_document_question(question: str, max_queries: int = 4) -> list[str]:
    """Split explicit multi-part prompts while always retaining the original query."""
    original = re.sub(r"\s+", " ", (question or "")).strip()
    if not original:
        return []
    parts = [part.strip(" \t\r\n-*") for part in _MULTI_SPLIT.split(question or "")]
    parts = [part for part in parts if len(part) >= 8]
    result = [original]
    for part in parts:
        cleaned = re.sub(r"^\d+[.)]\s*", "", part).strip()
        if cleaned and cleaned.lower() not in {item.lower() for item in result}:
            result.append(cleaned)
        if len(result) >= max(1, max_queries):
            break
    return result


def retrieval_limit(question: str) -> int:
    if is_broad_document_request(question):
        return 12
    queries = split_document_question(question)
    return 7 if len(queries) > 1 else 5


def context_budget(question: str) -> int:
    """Character budget for document excerpts; bounded to avoid runaway prompts."""
    if is_broad_document_request(question):
        return 24000
    if len(split_document_question(question)) > 1:
        return 18000
    return 12000
