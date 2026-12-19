import importlib.util
import json
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / "data" / "tai_khamti" / "tai_khamti_review_workflow.py"
spec = importlib.util.spec_from_file_location("tai_khamti_review_workflow", MODULE_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def complete_record(rights="approved_noncommercial"):
    return {
        "meaning_status": "verified", "script_status": "verified", "romanization_status": "verified",
        "variety_status": "confirmed", "variety": "India Tai Khamti; locality documented",
        "native_speaker_status": "approved", "rights_status": rights, "rights_evidence": "permission-ref-001",
        "consent_status": "not_required", "consent_evidence": "documented-basis-001",
        "community_approval_status": "approved", "community_approval_evidence": "community-record-001",
    }


def test_publication_gate_blocks_unreviewed_record():
    ok, blockers = mod.publication_gate({})
    assert not ok
    assert len(blockers) == 8


def test_all_gates_allow_noncommercial_publication():
    ok, blockers = mod.publication_gate(complete_record())
    assert ok and blockers == []


def test_commercial_requires_explicit_commercial_rights():
    record = complete_record("approved_noncommercial")
    assert mod.publication_gate(record)[0]
    assert record["rights_status"] != "approved_commercial"


def test_evidence_is_required_for_rights_consent_and_community():
    record = complete_record()
    record["rights_evidence"] = ""
    record["consent_evidence"] = ""
    record["community_approval_evidence"] = ""
    ok, blockers = mod.publication_gate(record)
    assert not ok
    assert "source_rights" in blockers
    assert "consent_or_documented_exemption" in blockers
    assert "community_approval" in blockers


def test_variety_and_romanization_must_be_named():
    record = complete_record()
    record["variety"] = ""
    record["romanization_system"] = ""
    ok, blockers = mod.publication_gate(record)
    assert not ok
    assert "variety_confirmation" in blockers


def test_export_filters_out_blocked_records(tmp_path):
    old_base, old_workflow = mod.BASE, mod.WORKFLOW
    try:
        mod.WORKFLOW = tmp_path / "workflow.json"
        records = [
            {"review_id": "ok", "legacy_record_id": 1, "category": "test", "reviewed_english_gloss": "hello", "reviewed_native_script": "x", "reviewed_romanization": "x", "romanization_system": "community system", "variety": "India variety", "source_id": "source", "review_history": [], **complete_record()},
            {"review_id": "blocked", "legacy_record_id": 2, "publication_status": "pending_review_not_for_rag", **complete_record(), "rights_status": "unknown"},
        ]
        mod.WORKFLOW.write_text(json.dumps({"records": records}), encoding="utf-8")
        out = tmp_path / "approved.json"
        result = mod.export_approved(out)
        data = json.loads(out.read_text(encoding="utf-8"))
        assert result["record_count"] == 1
        assert data["records"][0]["lexeme_or_phrase_id"] == "ok"
        assert data["records"][0]["commercial_use_allowed"] is False
    finally:
        mod.WORKFLOW = old_workflow
        mod.BASE = old_base


def test_initialize_creates_separate_copy_and_refuses_overwrite(tmp_path):
    old_queue, old_workflow = mod.QUEUE, mod.WORKFLOW
    try:
        mod.QUEUE = tmp_path / "queue.json"
        mod.WORKFLOW = tmp_path / "workflow.json"
        queue = {"dataset_id": "queue-v1", "records": [{"review_id": "legacy_phrase_1", "legacy_record_id": 1, "english_source": "hello", "native_script_candidate": "candidate", "romanization_candidate": "candidate romanization", "source_id": "internal_legacy_phrasebook"}]}
        mod.QUEUE.write_text(json.dumps(queue), encoding="utf-8")
        result = mod.initialize()
        assert result["record_count"] == 1
        assert json.loads(mod.QUEUE.read_text(encoding="utf-8")) == queue
        try:
            mod.initialize()
            assert False, "initialize should not overwrite existing review history"
        except FileExistsError:
            pass
    finally:
        mod.QUEUE, mod.WORKFLOW = old_queue, old_workflow


def test_apply_submission_records_history_and_keeps_commercial_false_without_commercial_rights(tmp_path):
    old_workflow = mod.WORKFLOW
    try:
        mod.WORKFLOW = tmp_path / "workflow.json"
        record = {"review_id": "legacy_phrase_1", "legacy_record_id": 1, "english_source": "hello", "native_script_candidate": "candidate", "romanization_candidate": "candidate romanization", "source_id": "internal_legacy_phrasebook", "review_history": [], "commercial_use_allowed": False}
        mod.WORKFLOW.write_text(json.dumps({"records": [record], "status": "human_review_in_progress_not_training_data"}), encoding="utf-8")
        submission = {
            "review_id": "legacy_phrase_1", "reviewer": {"reviewer_id": "reviewer-1", "role_or_qualification": "Tai Khamti language reviewer", "reviewed_at": "2026-12-19"},
            "reviewed_english_gloss": "hello", "reviewed_native_script": "checked script", "reviewed_romanization": "checked romanization", "romanization_system": "named community system", "variety": "India Tai Khamti; locality recorded",
            **complete_record("approved_noncommercial"), "review_notes": "Reviewed against cited source and speaker confirmation."
        }
        submission_path = tmp_path / "submission.json"
        submission_path.write_text(json.dumps(submission), encoding="utf-8")
        result = mod.apply_submission(submission_path)
        saved = json.loads(mod.WORKFLOW.read_text(encoding="utf-8"))["records"][0]
        assert result["publication_status"] == "approved_for_noncommercial_publication"
        assert saved["commercial_use_allowed"] is False
        assert len(saved["review_history"]) == 1
        assert mod.validate_workflow()["status"] == "passed"
        exported = tmp_path / "approved.json"
        export_result = mod.export_approved(exported)
        assert export_result["record_count"] == 1
    finally:
        mod.WORKFLOW = old_workflow
