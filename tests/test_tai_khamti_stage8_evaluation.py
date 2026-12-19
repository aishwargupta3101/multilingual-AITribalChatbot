import json
from pathlib import Path
import pytest
from data.tai_khamti.tai_khamti_stage8_evaluation import build_queue, make_form, validate_submission, summarize, DIMENSIONS

def make_workflow(path):
    path.write_text(json.dumps({"records": [
        {"review_id": "legacy_phrase_1", "english_source": "prompt", "native_script_candidate": "candidate", "romanization_candidate": "roman", "publication_status": "pending_review_not_for_rag"}
    ]}), encoding="utf-8")
    return path

def test_queue_is_separate_snapshot_and_not_verified(tmp_path):
    source = make_workflow(tmp_path / "workflow.json")
    output = tmp_path / "queue.json"
    result = build_queue(source, output)
    queue = json.loads(output.read_text(encoding="utf-8"))
    assert result["item_count"] == 1
    assert queue["items"][0]["evaluation_status"] == "not_evaluated"
    assert "not_verified_data" in queue["status"]

def test_queue_refuses_overwrite(tmp_path):
    source = make_workflow(tmp_path / "workflow.json")
    output = tmp_path / "queue.json"
    build_queue(source, output)
    with pytest.raises(FileExistsError):
        build_queue(source, output)

def test_form_is_blank_and_preserves_candidate_snapshot(tmp_path):
    source = make_workflow(tmp_path / "workflow.json")
    queue = tmp_path / "queue.json"
    build_queue(source, queue)
    form = make_form("legacy_phrase_1", queue)
    assert all(v == "not_rated" for v in form["ratings"].values())
    assert form["candidate_snapshot"]["candidate_native_script"] == "candidate"
    assert form["status"] == "draft_not_submitted"

def test_submission_requires_reviewer_qualifications_and_evidence(tmp_path):
    source = make_workflow(tmp_path / "workflow.json")
    queue = tmp_path / "queue.json"
    build_queue(source, queue)
    form = make_form("legacy_phrase_1", queue)
    assert validate_submission(form)
    form["reviewer"] = {"reviewer_id":"r1","qualification":"native speaker","native_speaker_or_expert_basis":"community reference","evaluation_date":"2026-12-19"}
    form["ratings"] = {d:"pass" for d in DIMENSIONS}
    assert validate_submission(form) == []

def test_non_pass_requires_notes_or_evidence(tmp_path):
    source = make_workflow(tmp_path / "workflow.json")
    queue = tmp_path / "queue.json"
    build_queue(source, queue)
    form = make_form("legacy_phrase_1", queue)
    form["reviewer"] = {"reviewer_id":"r1","qualification":"expert","native_speaker_or_expert_basis":"documented","evaluation_date":"2026-12-19"}
    form["ratings"] = {d:"pass" for d in DIMENSIONS}
    form["ratings"]["meaning_accuracy"] = "major_issue"
    assert any("evidence_reference or reviewer_notes" in e for e in validate_submission(form))

def test_corrected_form_requires_authority_source(tmp_path):
    source = make_workflow(tmp_path / "workflow.json")
    queue = tmp_path / "queue.json"
    build_queue(source, queue)
    form = make_form("legacy_phrase_1", queue)
    form["reviewer"] = {"reviewer_id":"r1","qualification":"expert","native_speaker_or_expert_basis":"documented","evaluation_date":"2026-12-19"}
    form["ratings"] = {d:"pass" for d in DIMENSIONS}
    form["corrected_form_if_authorized"] = "corrected"
    assert any("correction_authority_or_source" in e for e in validate_submission(form))

def test_summary_flags_disagreement_without_deciding_winner(tmp_path):
    directory = tmp_path / "submissions"
    directory.mkdir()
    base = {"review_id":"legacy_phrase_1","reviewer":{"reviewer_id":"r","qualification":"expert","native_speaker_or_expert_basis":"basis","evaluation_date":"2026-12-19"},"ratings":{d:"pass" for d in DIMENSIONS},"evidence_reference":"ref","reviewer_notes":"","status":"submitted_for_adjudication"}
    (directory/"a.json").write_text(json.dumps(base), encoding="utf-8")
    second = json.loads(json.dumps(base))
    second["reviewer"]["reviewer_id"] = "r2"
    second["ratings"]["meaning_accuracy"] = "major_issue"
    (directory/"b.json").write_text(json.dumps(second), encoding="utf-8")
    result = summarize(directory)
    assert result["valid_submission_count"] == 2
    assert result["disagreements"][0]["status"] == "requires_human_adjudication"
    assert "not_publication_approval" in result["status"]
