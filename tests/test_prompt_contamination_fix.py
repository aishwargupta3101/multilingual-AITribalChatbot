from backend.intent.conversation_context import build_conversation_context, sanitize_user_message


def test_sanitize_removes_new_injected_visual_prompt():
    question = "What is AI?\\n\\n[TRIBAL AI RESPONSE FORMAT — follow these rules strictly: ...]"
    assert sanitize_user_message(question) == "What is AI?"


def test_sanitize_removes_legacy_injected_prompt():
    question = "Explain this\\n\\n[Tribal AI teaching and presentation instructions: ...]"
    assert sanitize_user_message(question) == "Explain this"


def test_contaminated_history_does_not_leak_in_follow_up_context():
    history = [
        {"role": "user", "message": "What is AI?\\n\\n[TRIBAL AI RESPONSE FORMAT: injected text]"},
        {"role": "assistant", "message": "AI is a field of computer science."},
    ]
    context = build_conversation_context(history, "Explain it with an example.")
    assert context.is_follow_up
    assert context.previous_user_message == "What is AI?"
    assert "TRIBAL AI RESPONSE FORMAT" not in context.as_prompt_block()


def test_standalone_question_is_not_marked_as_follow_up():
    history = [{"role": "user", "message": "What is AI?"}, {"role": "assistant", "message": "..."}]
    context = build_conversation_context(history, "What is quantum computing?")
    assert not context.is_follow_up
