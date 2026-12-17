import json

import pytest

from backend.translation.translation_quality import (
    chrf,
    evaluate_jsonl,
    evaluate_records,
    sentence_bleu,
    translation_pair_capability,
)


def sample(**overrides):
    row = {
        "source_language": "english",
        "target_language": "hindi",
        "source_text": "Good morning.",
        "reference_translation": "सुप्रभात।",
        "candidate_translation": "सुप्रभात।",
        "review_status": "reviewed",
        "reviewer": "linguist-01",
        "language_variety": "standard Hindi",
    }
    row.update(overrides)
    return row


def test_exact_match_scores_are_one():
    assert sentence_bleu("a small test", "a small test") == pytest.approx(1.0)
    assert chrf("नमस्ते दुनिया", "नमस्ते दुनिया") == pytest.approx(1.0)


def test_mismatched_translation_scores_below_exact_match():
    assert sentence_bleu("completely different words", "a small test") < 1.0
    assert chrf("नमस्कार", "सुप्रभात") < 1.0


def test_unreviewed_records_are_excluded():
    report = evaluate_records([
        sample(),
        sample(review_status="pending", candidate_translation="wrong"),
    ])
    assert report["reviewed_examples"] == 1
    assert report["skipped_unreviewed_examples"] == 1
    assert report["language_pairs"][0]["reviewed_examples"] == 1


def test_records_are_grouped_by_normalized_language_pair():
    report = evaluate_records([
        sample(),
        sample(source_language="eng", target_language="hin"),
    ])
    assert len(report["language_pairs"]) == 1
    assert report["language_pairs"][0]["source_language"] == "english"
    assert report["language_pairs"][0]["target_language"] == "hindi"
    assert report["language_pairs"][0]["reviewed_examples"] == 2


def test_empty_reference_or_candidate_is_rejected():
    with pytest.raises(ValueError, match="empty reference or candidate"):
        evaluate_records([sample(candidate_translation=" ")])


def test_missing_fields_are_rejected():
    row = sample()
    del row["review_status"]
    with pytest.raises(ValueError, match="review_status"):
        evaluate_records([row])


def test_capability_report_does_not_claim_quality_validation():
    result = translation_pair_capability("english", "hindi")
    assert result["status"] == "generic_route_configured"
    assert result["quality_validated"] is False


def test_meitei_route_is_reported_as_special():
    result = translation_pair_capability("english", "manipuri_mtei")
    assert result["status"] == "special_route_configured"
    assert result["quality_validated"] is False


def test_experimental_and_tai_khamti_are_not_generic_translation_routes():
    assert translation_pair_capability("english", "gondi")["status"] == "not_enabled"
    assert translation_pair_capability("english", "tai_khamti")["status"] == "not_enabled"


def test_unknown_language_is_unsupported():
    assert translation_pair_capability("english", "unknown_lang")["status"] == "unsupported"


def test_jsonl_reader_and_report(tmp_path):
    dataset = tmp_path / "reviewed.jsonl"
    dataset.write_text(json.dumps(sample(), ensure_ascii=False) + "\n", encoding="utf-8")
    report = evaluate_jsonl(dataset)
    assert report["reviewed_examples"] == 1
    assert report["average_chrf"] == 1.0
