"""Human review workflow for the Tai Khamti legacy phrasebook.

This tool manages a separate review copy. It never edits the original phrasebook,
source review queue, or FAISS index.
"""
from __future__ import annotations
import argparse
import json
import os
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

BASE = Path(__file__).resolve().parent
DATASETS = BASE / "datasets"
QUEUE = DATASETS / "tai_khamti_legacy_phrasebook_review_queue.json"
WORKFLOW = DATASETS / "tai_khamti_legacy_phrasebook_review_workflow.json"
DEFAULT_EXPORT = DATASETS / "tai_khamti_verified_phrasebook_v1.json"

STATUS_FIELDS = {
    "meaning_status": {"pending", "verified", "corrected", "rejected"},
    "script_status": {"pending", "verified", "corrected", "rejected"},
    "romanization_status": {"pending", "verified", "corrected", "rejected"},
    "variety_status": {"pending", "confirmed", "rejected"},
    "native_speaker_status": {"pending", "approved", "rejected"},
    "rights_status": {"unknown", "permission_required", "approved_noncommercial", "approved_commercial", "prohibited"},
    "consent_status": {"not_assessed", "granted", "not_required", "denied"},
    "community_approval_status": {"pending", "approved", "rejected"},
}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def publication_gate(record: dict) -> tuple[bool, list[str]]:
    checks = {
        "meaning_review": record.get("meaning_status") in {"verified", "corrected"},
        "script_review": record.get("script_status") in {"verified", "corrected"},
        "romanization_review": record.get("romanization_status") in {"verified", "corrected"},
        "variety_confirmation": record.get("variety_status") == "confirmed" and bool(record.get("variety")),
        "native_speaker_approval": record.get("native_speaker_status") == "approved",
        "source_rights": record.get("rights_status") in {"approved_noncommercial", "approved_commercial"} and bool(record.get("rights_evidence")),
        "consent_or_documented_exemption": record.get("consent_status") in {"granted", "not_required"} and bool(record.get("consent_evidence")),
        "community_approval": record.get("community_approval_status") == "approved" and bool(record.get("community_approval_evidence")),
    }
    missing = [name for name, passed in checks.items() if not passed]
    return not missing, missing


def initialize() -> dict:
    if WORKFLOW.exists():
        raise FileExistsError(f"Review workflow already exists: {WORKFLOW}. Back it up; do not reinitialize over reviews.")
    if not QUEUE.exists():
        raise FileNotFoundError(f"Review queue not found: {QUEUE}. Run build_tai_khamti_legacy_review_queue first.")
    queue = read_json(QUEUE)
    if not isinstance(queue, dict) or not isinstance(queue.get("records"), list):
        raise ValueError("Review queue must be an object containing a records list")
    records = []
    seen = set()
    for source in queue["records"]:
        rid = source.get("review_id")
        if not rid or rid in seen:
            raise ValueError(f"Missing or duplicate review_id: {rid!r}")
        seen.add(rid)
        records.append({
            **source,
            "source_snapshot": {
                "english_source": source.get("english_source"),
                "native_script_candidate": source.get("native_script_candidate"),
                "romanization_candidate": source.get("romanization_candidate"),
                "category": source.get("category"),
                "legacy_record_id": source.get("legacy_record_id"),
            },
            "reviewed_english_gloss": None,
            "reviewed_native_script": None,
            "reviewed_romanization": None,
            "romanization_system": None,
            "variety": None,
            "meaning_status": "pending",
            "script_status": "pending",
            "romanization_status": "pending",
            "variety_status": "pending",
            "native_speaker_status": "pending",
            "rights_status": "unknown",
            "rights_evidence": None,
            "consent_status": "not_assessed",
            "consent_evidence": None,
            "community_approval_status": "pending",
            "community_approval_evidence": None,
            "review_history": [],
            "publication_status": "pending_review_not_for_rag",
            "commercial_use_allowed": False,
            "publication_blockers": ["all_review_and_rights_gates_pending"],
        })
    result = {
        "dataset_id": "tai_khamti_legacy_phrasebook_review_workflow_v1",
        "status": "human_review_in_progress_not_training_data",
        "source_dataset_id": queue.get("dataset_id"),
        "source_file": "tai_khamti_legacy_phrasebook_review_queue.json",
        "record_count": len(records),
        "records": records,
        "policy": "Separate review copy only. Source phrasebook and FAISS index are never modified. No record is publishable until every independent review, rights, consent and community gate passes.",
    }
    atomic_write(WORKFLOW, result)
    return result


def make_template(review_id: str) -> dict:
    workflow = read_json(WORKFLOW)
    record = next((r for r in workflow["records"] if r["review_id"] == review_id), None)
    if record is None:
        raise KeyError(f"Unknown review_id: {review_id}")
    return {
        "review_id": review_id,
        "reviewer": {"reviewer_id": "", "role_or_qualification": "", "reviewed_at": date.today().isoformat()},
        "reviewed_english_gloss": record.get("reviewed_english_gloss") or record.get("english_source"),
        "reviewed_native_script": record.get("reviewed_native_script") or record.get("native_script_candidate"),
        "reviewed_romanization": record.get("reviewed_romanization") or record.get("romanization_candidate"),
        "romanization_system": record.get("romanization_system"),
        "variety": record.get("variety"),
        "meaning_status": "pending",
        "script_status": "pending",
        "romanization_status": "pending",
        "variety_status": "pending",
        "native_speaker_status": "pending",
        "rights_status": "unknown",
        "rights_evidence": "",
        "consent_status": "not_assessed",
        "consent_evidence": "",
        "community_approval_status": "pending",
        "community_approval_evidence": "",
        "review_notes": "",
    }


def apply_submission(submission_path: Path) -> dict:
    workflow = read_json(WORKFLOW)
    submission = read_json(submission_path)
    if not isinstance(submission, dict):
        raise ValueError("Submission must be a JSON object")
    rid = submission.get("review_id")
    record = next((r for r in workflow["records"] if r["review_id"] == rid), None)
    if record is None:
        raise KeyError(f"Unknown review_id: {rid}")
    reviewer = submission.get("reviewer") or {}
    if not reviewer.get("reviewer_id", "").strip() or not reviewer.get("role_or_qualification", "").strip():
        raise ValueError("reviewer.reviewer_id and reviewer.role_or_qualification are required")
    try:
        date.fromisoformat(reviewer.get("reviewed_at", ""))
    except ValueError as exc:
        raise ValueError("reviewer.reviewed_at must be an ISO date (YYYY-MM-DD)") from exc
    for field, allowed in STATUS_FIELDS.items():
        if submission.get(field) not in allowed:
            raise ValueError(f"{field} must be one of: {', '.join(sorted(allowed))}")
    for field in ("reviewed_english_gloss", "reviewed_native_script", "reviewed_romanization", "romanization_system", "variety"):
        value = submission.get(field)
        if value is not None and not isinstance(value, str):
            raise ValueError(f"{field} must be a string or null")
    if submission["variety_status"] == "confirmed" and not (submission.get("variety") or "").strip():
        raise ValueError("A confirmed variety requires a specific variety/locality value")
    if submission["romanization_status"] in {"verified", "corrected"} and not (submission.get("romanization_system") or "").strip():
        raise ValueError("Verified/corrected Romanization requires a named Romanization system")
    if submission["rights_status"] in {"approved_noncommercial", "approved_commercial"} and not (submission.get("rights_evidence") or "").strip():
        raise ValueError("Approved rights status requires rights_evidence (license/permission reference)")
    if submission["consent_status"] in {"granted", "not_required"} and not (submission.get("consent_evidence") or "").strip():
        raise ValueError("Consent granted/not_required requires a consent record or documented basis")
    if submission["community_approval_status"] == "approved" and not (submission.get("community_approval_evidence") or "").strip():
        raise ValueError("Community approval requires community_approval_evidence")

    mutable_fields = [*STATUS_FIELDS, "reviewed_english_gloss", "reviewed_native_script", "reviewed_romanization", "romanization_system", "variety", "rights_evidence", "consent_evidence", "community_approval_evidence"]
    before = {field: record.get(field) for field in mutable_fields}
    for field in mutable_fields:
        if field in submission:
            record[field] = submission[field]
    record["speaker_consent_reference"] = record.get("consent_evidence")
    record["native_speaker_review_status"] = record["native_speaker_status"]
    record["review_history"].append({
        "reviewer": reviewer,
        "submitted_at": reviewer["reviewed_at"],
        "changed_fields": [field for field in mutable_fields if before.get(field) != record.get(field)],
        "review_notes": submission.get("review_notes", ""),
    })
    eligible, blockers = publication_gate(record)
    if eligible:
        record["publication_status"] = "approved_for_noncommercial_publication" if record["rights_status"] == "approved_noncommercial" else "approved_for_commercial_publication"
        record["commercial_use_allowed"] = record["rights_status"] == "approved_commercial"
        record["publication_blockers"] = []
    else:
        record["publication_status"] = "pending_review_not_for_rag"
        record["commercial_use_allowed"] = False
        record["publication_blockers"] = blockers
    workflow["status"] = "reviewed_records_present_not_training_data"
    atomic_write(WORKFLOW, workflow)
    return {"review_id": rid, "publication_status": record["publication_status"], "commercial_use_allowed": record["commercial_use_allowed"], "publication_blockers": record["publication_blockers"]}


def validate_workflow() -> dict:
    workflow = read_json(WORKFLOW)
    errors = []
    records = workflow.get("records")
    if not isinstance(records, list):
        errors.append("records must be a list")
        records = []
    ids = [r.get("review_id") for r in records]
    if len(ids) != len(set(ids)):
        errors.append("duplicate review_id values")
    for record in records:
        eligible, blockers = publication_gate(record)
        if eligible and record.get("publication_status") == "pending_review_not_for_rag":
            errors.append(f"{record.get('review_id')}: all gates pass but publication status is pending")
        if record.get("commercial_use_allowed") and record.get("rights_status") != "approved_commercial":
            errors.append(f"{record.get('review_id')}: commercial use true without commercial rights approval")
        if record.get("publication_status", "").startswith("approved_") and not eligible:
            errors.append(f"{record.get('review_id')}: published with blockers {blockers}")
        if not eligible and record.get("commercial_use_allowed"):
            errors.append(f"{record.get('review_id')}: blocked record has commercial use enabled")
    return {"status": "passed" if not errors else "failed", "record_count": len(records), "publishable_count": sum(r.get("publication_status", "").startswith("approved_") for r in records), "errors": errors, "note": "Validation checks workflow metadata only; it does not independently verify language accuracy, consent, rights or community approval."}


def export_approved(output: Path) -> dict:
    workflow = read_json(WORKFLOW)
    approved = []
    for record in workflow.get("records", []):
        eligible, _ = publication_gate(record)
        if not eligible:
            continue
        approved.append({
            "lexeme_or_phrase_id": record["review_id"],
            "legacy_record_id": record.get("legacy_record_id"),
            "category": record.get("category"),
            "english": record.get("reviewed_english_gloss"),
            "native_script": record.get("reviewed_native_script"),
            "romanization": record.get("reviewed_romanization"),
            "romanization_system": record.get("romanization_system"),
            "variety": record.get("variety"),
            "source_id": record.get("source_id"),
            "rights_status": record.get("rights_status"),
            "rights_evidence": record.get("rights_evidence"),
            "consent_status": record.get("consent_status"),
            "consent_evidence": record.get("consent_evidence"),
            "community_approval_evidence": record.get("community_approval_evidence"),
            "native_speaker_review_status": record.get("native_speaker_status"),
            "commercial_use_allowed": record.get("rights_status") == "approved_commercial",
            "publication_status": record.get("publication_status"),
            "review_history": record.get("review_history", []),
        })
    result = {
        "dataset_id": "tai_khamti_verified_phrasebook_v1",
        "status": "approved_records_only",
        "record_count": len(approved),
        "records": approved,
        "policy": "Export contains only records passing every review, rights, consent and community gate. This export does not automatically update or rebuild any RAG/FAISS index.",
    }
    atomic_write(output, result)
    return {"output": str(output), "record_count": len(approved), "commercially_cleared_count": sum(r["commercial_use_allowed"] for r in approved), "status": "passed"}


def main() -> None:
    parser = argparse.ArgumentParser(description="Tai Khamti phrasebook human-review workflow")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="Create workflow from the Stage 4 review queue; refuses to overwrite")
    template = sub.add_parser("template", help="Create a blank review submission for one record")
    template.add_argument("--review-id", required=True)
    template.add_argument("--output", type=Path, required=True)
    apply = sub.add_parser("apply", help="Apply a completed review JSON submission")
    apply.add_argument("--submission", type=Path, required=True)
    sub.add_parser("validate", help="Validate workflow gates and invariants")
    sub.add_parser("summary", help="Show review status counts")
    export = sub.add_parser("export-approved", help="Export only records that pass every gate")
    export.add_argument("--output", type=Path, default=DEFAULT_EXPORT)
    args = parser.parse_args()
    if args.command == "init":
        result = initialize()
        print(json.dumps({"status": result["status"], "record_count": result["record_count"], "workflow_file": str(WORKFLOW)}, ensure_ascii=False, indent=2))
    elif args.command == "template":
        atomic_write(args.output, make_template(args.review_id))
        print(json.dumps({"status": "template_created", "output": str(args.output), "review_id": args.review_id}, indent=2))
    elif args.command == "apply":
        print(json.dumps(apply_submission(args.submission), ensure_ascii=False, indent=2))
    elif args.command == "validate":
        result = validate_workflow()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if result["status"] != "passed":
            raise SystemExit(1)
    elif args.command == "summary":
        workflow = read_json(WORKFLOW)
        records = workflow.get("records", [])
        counts = {}
        for record in records:
            status = record.get("publication_status", "unknown")
            counts[status] = counts.get(status, 0) + 1
        print(json.dumps({"record_count": len(records), "publication_status_counts": counts}, ensure_ascii=False, indent=2))
    elif args.command == "export-approved":
        print(json.dumps(export_approved(args.output), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
