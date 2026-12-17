import pytest

from backend.speech.voice_quality_evaluation import (
    error_rates, evaluate_stt, evaluate_tts, evaluate_voice_conversations,
)


def test_error_rates_exact_match():
    assert error_rates("Hello world", "hello world") == {"wer": 0.0, "cer": 0.0}


def test_error_rates_substitution():
    result = error_rates("hello world", "hello word")
    assert result["wer"] == pytest.approx(50.0)
    assert result["cer"] > 0


def test_stt_aggregates_language_and_latency():
    result = evaluate_stt([
        {"language": "hindi", "reference": "namaste duniya", "hypothesis": "namaste duniya", "latency_ms": 100},
        {"language": "hindi", "reference": "namaste", "hypothesis": "namaste", "latency_ms": 300},
    ])
    row = result["languages"]["hindi"]
    assert row["samples"] == 2
    assert row["wer_percent"] == 0
    assert row["average_latency_ms"] == 200


def test_stt_rejects_empty_reference():
    with pytest.raises(ValueError):
        evaluate_stt([{"language": "english", "reference": "", "hypothesis": "hello"}])


def test_tts_requires_review_and_minimum_samples():
    records = [{
        "language": "tamil", "generated": True, "reviewer": "reviewer-1",
        "intelligibility": 5, "pronunciation": 4, "naturalness": 4, "script_match": 5,
    }]
    result = evaluate_tts(records, minimum_reviewed_samples=2)
    assert result["languages"]["tamil"]["reviewed_samples"] == 1
    assert result["languages"]["tamil"]["quality_review_passed"] is False


def test_tts_passes_only_when_threshold_met():
    records = [{
        "language": "bengali", "generated": True, "reviewer": "reviewer-1",
        "intelligibility": 5, "pronunciation": 4, "naturalness": 4, "script_match": 5,
    }] * 2
    result = evaluate_tts(records, minimum_reviewed_samples=2)
    assert result["languages"]["bengali"]["quality_review_passed"] is True


def test_tts_failed_generation_not_counted_as_reviewed():
    result = evaluate_tts([{"language": "urdu", "generated": False}])
    row = result["languages"]["urdu"]
    assert row["generation_success_rate_percent"] == 0
    assert row["reviewed_samples"] == 0


def test_voice_conversation_success_and_latency():
    result = evaluate_voice_conversations([
        {"language": "english", "success": True, "latency_ms": 1000},
        {"language": "english", "success": False, "latency_ms": 3000},
    ])
    row = result["languages"]["english"]
    assert row["success_rate_percent"] == 50
    assert row["average_latency_ms"] == 2000


def test_invalid_tts_rating_rejected():
    with pytest.raises(ValueError):
        evaluate_tts([{
            "language": "hindi", "generated": True, "reviewer": "r",
            "intelligibility": 6, "pronunciation": 4, "naturalness": 4, "script_match": 4,
        }])
