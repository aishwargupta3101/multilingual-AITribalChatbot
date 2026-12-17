from backend.document_processing.document_query_planner import (
    context_budget, is_broad_document_request, retrieval_limit,
    split_document_question,
)


def test_split_keeps_original_and_explicit_subquestions():
    result = split_document_question("Explain photosynthesis? Compare it with respiration?")
    assert result[0] == "Explain photosynthesis? Compare it with respiration?"
    assert any("Compare" in item for item in result[1:])


def test_numbered_multi_part_question_is_split():
    result = split_document_question("Answer these:\n1. Explain cells\n2. Explain tissues")
    assert len(result) >= 2
    assert any("Explain cells" in item for item in result)


def test_broad_document_request_gets_larger_bounded_context():
    question = "Summarize the entire document and explain everything"
    assert is_broad_document_request(question)
    assert retrieval_limit(question) == 12
    assert context_budget(question) == 24000


def test_simple_question_uses_smaller_budget():
    assert retrieval_limit("What is osmosis?") == 5
    assert context_budget("What is osmosis?") == 12000
