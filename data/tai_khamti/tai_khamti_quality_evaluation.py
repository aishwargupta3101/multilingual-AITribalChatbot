"""Read-only dataset readiness audit and human-evaluation templates for Tai Khamti.

This module never edits the review workflow, source phrasebook, review queue, or FAISS.
It measures metadata completeness and review-gate state; it does not judge linguistic accuracy.
"""
from __future__ import annotations
import argparse
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE = Path(__file__).resolve().parent
DATASETS = BASE / "datasets"
WORKFLOW = DATASETS / "tai_khamti_legacy_phrasebook_review_workflow.json"
DEFAULT_REPORT = DATASETS / "tai_khamti_quality_readiness_report_v1.json"
DEFAULT_EVAL_TEMPLATE = DATASETS / "tai_khamti_human_evaluation_template_v1.json"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip()).casefold()


def audit_workflow(path: Path = WORKFLOW) -> dict:
    workflow = read_json(path)
    records = workflow.get("records")
    if not isinstance(records, list):
        raise ValueError("Workflow JSON must contain a records list")
    ids = [r.get("review_id") for r in records]
    duplicate_ids = sorted(k for k, n in Counter(ids).items() if k and n > 1)
    field_counts = Counter()
    duplicate_candidates: dict[str, list[str]] = defaultdict(list)
    repeated_review_events = []
    status_counts = Counter()
    records_with_history = 0
    total_history = 0
    for record in records:
        status_counts[str(record.get("publication_status", "unknown"))] += 1
        for field in ("reviewed_english_gloss", "reviewed_native_script", "reviewed_romanization", "romanization_system", "variety"):
            if str(record.get(field) or "").strip():
                field_counts[field] += 1
        for field in ("reviewed_native_script", "reviewed_romanization", "reviewed_english_gloss"):
            value = norm(record.get(field))
            if value:
                duplicate_candidates[f"{field}:{value}"].append(str(record.get("review_id")))
        history = record.get("review_history") or []
        total_history += len(history)
        if history:
            records_with_history += 1
        event_keys = Counter()
        for event in history:
            reviewer = (event.get("reviewer") or {}).get("reviewer_id", "")
            day = event.get("submitted_at", "")
            key = (str(reviewer).strip(), str(day).strip())
            if all(key):
                event_keys[key] += 1
        for (reviewer, day), count in event_keys.items():
            if count > 1:
                repeated_review_events.append({"review_id": record.get("review_id"), "reviewer_id": reviewer, "submitted_at": day, "count": count, "flag": "possible_duplicate_submission_review_manually"})
    duplicate_values = [
        {"field_and_value": key, "review_ids": sorted(set(value_ids))}
        for key, value_ids in duplicate_candidates.items() if len(set(value_ids)) > 1
    ]
    n = len(records)
    publishable = sum(str(r.get("publication_status", "")).startswith("approved_") for r in records)
    report = {
        "report_id": "tai_khamti_quality_readiness_report_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_workflow": str(path),
        "source_workflow_dataset_id": workflow.get("dataset_id"),
        "record_count": n,
        "publication_status_counts": dict(status_counts),
        "records_with_review_history": records_with_history,
        "review_history_event_count": total_history,
        "field_completeness_counts": dict(field_counts),
        "field_completeness_percent": {field: round((count / n * 100), 2) if n else 0 for field, count in field_counts.items()},
        "duplicate_review_id_count": len(duplicate_ids),
        "duplicate_review_ids": duplicate_ids,
        "possible_duplicate_review_events": repeated_review_events,
        "duplicate_candidate_value_groups": duplicate_values,
        "publishable_record_count": publishable,
        "quality_assessment": {
            "metadata_audit": "completed",
            "linguistic_accuracy": "not_evaluated_requires_qualified_human_review",
            "script_and_romanization_accuracy": "not_evaluated_requires_qualified_human_review",
            "variety_consistency": "not_evaluated_requires_native_speaker_or_expert_confirmation",
            "source_rights_and_consent": "not_independently_verified",
            "audio_or_speech_quality": "not_evaluated_no_audio_assessment_in_this_stage",
            "rag_readiness": "not_approved_by_this_report"
        },
        "warnings": [
            "This is a structural and metadata audit, not a language-quality score.",
            "Duplicate candidate values are review leads; identical strings may be valid and must not be auto-deleted.",
            "Repeated reviewer submissions are flagged for manual inspection and are not automatically removed.",
            "No record is added to RAG, FAISS, training, or production data by this audit."
        ]
    }
    return report


def make_evaluation_template(output: Path = DEFAULT_EVAL_TEMPLATE) -> dict:
    payload = {
        "evaluation_id": "tai_khamti_human_evaluation_v1",
        "status": "blank_template_not_evaluation_results",
        "instructions": "A qualified reviewer must evaluate one reviewed phrase at a time. Do not infer or invent answers. Attach evidence and reviewer credentials. This template does not verify language data.",
        "reviewer": {"reviewer_id": "", "qualification": "", "native_speaker_or_expert_basis": "", "evaluation_date": ""},
        "items": [],
        "item_schema": {
            "review_id": "",
            "source_prompt_or_english_gloss": "",
            "candidate_native_script": "",
            "candidate_romanization": "",
            "named_romanization_system": "",
            "specific_variety_locality": "",
            "meaning_accuracy": "not_rated",
            "script_accuracy": "not_rated",
            "romanization_accuracy": "not_rated",
            "naturalness": "not_rated",
            "cultural_or_contextual_appropriateness": "not_rated",
            "issue_tags": [],
            "corrected_form_if_authorized": "",
            "evidence_reference": "",
            "reviewer_notes": ""
        },
        "rating_values": ["not_rated", "pass", "minor_issue", "major_issue", "incorrect", "not_applicable"],
        "policy": "No aggregate quality score may be reported until a documented sample, reviewer qualifications, adjudication process, and evaluation results exist. Do not export or connect this template to RAG."
    }
    write_json(output, payload)
    return {"status": "template_created", "output": str(output), "item_count": 0}


def main() -> None:
    parser = argparse.ArgumentParser(description="Tai Khamti read-only quality readiness audit")
    sub = parser.add_subparsers(dest="command", required=True)
    audit = sub.add_parser("audit", help="Audit workflow completeness and review metadata")
    audit.add_argument("--workflow", type=Path, default=WORKFLOW)
    audit.add_argument("--output", type=Path, default=DEFAULT_REPORT)
    template = sub.add_parser("evaluation-template", help="Create a blank human evaluation template")
    template.add_argument("--output", type=Path, default=DEFAULT_EVAL_TEMPLATE)
    args = parser.parse_args()
    if args.command == "audit":
        report = audit_workflow(args.workflow)
        write_json(args.output, report)
        print(json.dumps({"status": "passed", "record_count": report["record_count"], "records_with_review_history": report["records_with_review_history"], "review_history_event_count": report["review_history_event_count"], "possible_duplicate_review_event_count": len(report["possible_duplicate_review_events"]), "publishable_record_count": report["publishable_record_count"], "report": str(args.output), "note": "Metadata only; no linguistic accuracy or legal rights are verified."}, ensure_ascii=False, indent=2))
    elif args.command == "evaluation-template":
        print(json.dumps(make_evaluation_template(args.output), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
