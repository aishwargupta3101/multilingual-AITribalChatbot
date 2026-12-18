import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.intent.conversation_context import build_conversation_context
def test_follow_up_uses_previous_exchange():
    history = [
        {"role": "user", "message": "Explain photosynthesis."},
        {"role": "assistant", "message": "Plants convert light into chemical energy."},
    ]
    result = build_conversation_context(history, "How does it work?")
    assert result.is_follow_up
    prompt = result.as_prompt_block()
    assert "Explain photosynthesis." in prompt
    assert "Plants convert light" in prompt
def test_new_standalone_question_does_not_pull_old_context():
    history = [
        {"role": "user", "message": "Explain photosynthesis."},
        {"role": "assistant", "message": "Plants convert light into chemical energy."},
    ]
    result = build_conversation_context(history, "What is the capital of Japan?")
    assert not result.is_follow_up
    assert result.as_prompt_block() == ""
def test_short_elliptical_follow_up_is_detected():
    history = [{"role": "user", "message": "Explain binary search."}]
    result = build_conversation_context(history, "More examples")
    assert result.is_follow_up
    assert result.previous_user_message == "Explain binary search."

def test_hindi_follow_up_is_detected():
    history = [{"role": "user", "message": "प्रकाश संश्लेषण क्या है?"}]
    result = build_conversation_context(history, "इसके चरण बताओ")
    assert result.is_follow_up

def test_greeting_and_thanks_are_not_follow_ups():
    history = [{"role": "user", "message": "Explain AI."}]
    assert not build_conversation_context(history, "Hello").is_follow_up
    assert not build_conversation_context(history, "Thanks").is_follow_up
def test_empty_or_invalid_history_is_safe():
    assert not build_conversation_context([], "What about it?").is_follow_up
    assert not build_conversation_context([None, {"role": "tool"}], "What about it?").is_follow_up
def test_context_is_bounded_and_does_not_mutate_history():
    history = [
        {"role": "user", "message": "A" * 3000},
        {"role": "assistant", "message": "B" * 3000},
    ]
    original = [dict(x) for x in history]
    result = build_conversation_context(history, "Explain more", max_chars=700)
    assert result.is_follow_up
    assert len(result.as_prompt_block(max_chars=700)) <= 700
    assert history == original
