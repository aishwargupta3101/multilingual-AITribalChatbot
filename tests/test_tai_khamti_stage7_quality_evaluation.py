import json
from pathlib import Path
from data.tai_khamti.tai_khamti_quality_evaluation import audit_workflow, make_evaluation_template


def sample_workflow(tmp_path):
    path = tmp_path / "workflow.json"
    path.write_text(json.dumps({"dataset_id": "test", "records": [
        {"review_id": "r1", "publication_status": "pending_review_not_for_rag", "reviewed_english_gloss": "hello", "reviewed_native_script": "abc", "reviewed_romanization": "abc", "review_history": [
            {"reviewer": {"reviewer_id": "rev1"}, "submitted_at": "2026-12-19"},
            {"reviewer": {"reviewer_id": "rev1"}, "submitted_at": "2026-12-19"}
        ]},
        {"review_id": "r2", "publication_status": "pending_review_not_for_rag", "reviewed_english_gloss": "goodbye", "reviewed_native_script": "xyz", "reviewed_romanization": "abc", "review_history": []}
    ]}), encoding="utf-8")
    return path


def test_audit_counts_records_and_never_claims_language_accuracy(tmp_path):
    report = audit_workflow(sample_workflow(tmp_path))
    assert report["record_count"] == 2
    assert report["publishable_record_count"] == 0
    assert report["quality_assessment"]["linguistic_accuracy"].startswith("not_evaluated")


def test_audit_flags_repeated_review_events_without_deleting(tmp_path):
    report = audit_workflow(sample_workflow(tmp_path))
    assert len(report["possible_duplicate_review_events"]) == 1
    assert report["possible_duplicate_review_events"][0]["count"] == 2
    assert report["review_history_event_count"] == 2


def test_duplicate_candidate_values_are_review_leads(tmp_path):
    report = audit_workflow(sample_workflow(tmp_path))
    assert report["duplicate_candidate_value_groups"]
    assert "must not be auto-deleted" in report["warnings"][1]


def test_evaluation_template_is_empty_and_explicitly_not_results(tmp_path):
    out = tmp_path / "eval.json"
    result = make_evaluation_template(out)
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert result["item_count"] == 0
    assert payload["status"] == "blank_template_not_evaluation_results"
    assert payload["items"] == []
