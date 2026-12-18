from backend.services.chat_service import ChatService


def test_chat_service_builds_comparison_reasoning_context():
    context = ChatService._build_reasoning_context(
        "Compare PostgreSQL versus MongoDB", intent="comparison", context_turns=0
    )
    assert "comparative" in context
    assert "consistent criteria" in context
    assert "private chain-of-thought" in context


def test_chat_service_builds_math_reasoning_context():
    context = ChatService._build_reasoning_context(
        "Solve this equation", intent="math", context_turns=0
    )
    assert "mathematical" in context
    assert "Check units" in context


def test_chat_service_reasoning_context_is_failure_safe(monkeypatch):
    from backend.services import chat_service

    def fail(*args, **kwargs):
        raise RuntimeError("test failure")

    monkeypatch.setattr(chat_service.advanced_reasoning_engine, "analyze", fail)
    assert ChatService._build_reasoning_context("Explain APIs") == ""
