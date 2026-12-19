"""Stage 8: separate, evidence-backed human evaluation sessions for Tai Khamti.

This tool creates an evaluation queue and blank reviewer forms from the Stage 5
review workflow. It never edits the source workflow, Stage 4 queue, FAISS, RAG,
or training data. A rating is an evaluation observation, not publication approval.
"""
from __future__ import annotations
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE = Path(__file__).resolve().parent
DATASETS = BASE / "datasets"
WORKFLOW = DATASETS / "tai_khamti_legacy_phrasebook_review_workflow.json"
QUEUE = DATASETS / "tai_khamti_stage8_evaluation_queue_v1.json"
RUBRIC = DATASETS / "tai_khamti_human_evaluation_rubric_v1.json"
SUBMISSIONS = DATASETS / "tai_khamti_stage8_evaluation_submissions"
RATINGS = {"not_rated", "pass", "minor_issue", "major_issue", "incorrect", "not_applicable"}
DIMENSIONS = (
    "meaning_accuracy", "script_accuracy", "romanization_accuracy",
    "naturalness", "cultural_or_contextual_appropriateness",
)

def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))

def write_json(path: Path, payload: Any, *, overwrite: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite existing file: {path}")
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def build_queue(workflow_path: Path = WORKFLOW, output: Path = QUEUE) -> dict:
    workflow = read_json(workflow_path)
    records = workflow.get("records")
    if not isinstance(records, list):
        raise ValueError("Workflow JSON must contain a records list")
    items = []
    for record in records:
        items.append({
            "review_id": record.get("review_id"),
            "source_prompt_or_english_gloss": record.get("reviewed_english_gloss") or record.get("english_source", ""),
            "candidate_native_script": record.get("reviewed_native_script") or record.get("native_script_candidate", ""),
            "candidate_romanization": record.get("reviewed_romanization") or record.get("romanization_candidate", ""),
            "named_romanization_system": record.get("romanization_system", ""),
            "specific_variety_locality": record.get("variety", ""),
            "source_publication_status": record.get("publication_status", "unknown"),
            "evaluation_status": "not_evaluated",
        })
    payload = {
        "queue_id": "tai_khamti_stage8_evaluation_queue_v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_workflow": str(workflow_path),
        "status": "evaluation_queue_only_not_verified_data",
        "item_count": len(items),
        "items": items,
        "policy": "Queue is a separate snapshot. Items are not verified, approved, training data, or RAG data. Evaluation ratings do not override rights, consent, community, or publication gates.",
    }
    write_json(output, payload)
    return {"status": "created", "item_count": len(items), "output": str(output)}

def make_form(review_id: str, queue_path: Path = QUEUE, output: Path | None = None) -> dict:
    queue = read_json(queue_path)
    matches = [item for item in queue.get("items", []) if item.get("review_id") == review_id]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one queue item for {review_id!r}; found {len(matches)}")
    item = matches[0]
    form = {
        "submission_id": "",
        "review_id": review_id,
        "reviewer": {
            "reviewer_id": "",
            "qualification": "",
            "native_speaker_or_expert_basis": "",
            "specific_variety_locality": "",
            "evaluation_date": "",
        },
        "candidate_snapshot": {
            "source_prompt_or_english_gloss": item["source_prompt_or_english_gloss"],
            "candidate_native_script": item["candidate_native_script"],
            "candidate_romanization": item["candidate_romanization"],
            "named_romanization_system": item["named_romanization_system"],
            "specific_variety_locality": item["specific_variety_locality"],
        },
        "ratings": {dimension: "not_rated" for dimension in DIMENSIONS},
        "issue_tags": [],
        "evidence_reference": "",
        "reviewer_notes": "",
        "corrected_form_if_authorized": "",
        "correction_authority_or_source": "",
        "status": "draft_not_submitted",
        "policy": "Do not guess or use model output as evidence. A correction may be entered only when the reviewer is authorized and supplies supporting evidence. This evaluation is not publication approval.",
    }
    if output is not None:
        write_json(output, form)
    return form

def validate_submission(payload: dict) -> list[str]:
    errors = []
    if not payload.get("review_id"):
        errors.append("review_id is required")
    reviewer = payload.get("reviewer") or {}
    for key in ("reviewer_id", "qualification", "native_speaker_or_expert_basis", "evaluation_date"):
        if not str(reviewer.get(key, "")).strip():
            errors.append(f"reviewer.{key} is required")
    ratings = payload.get("ratings") or {}
    for dimension in DIMENSIONS:
        if ratings.get(dimension) not in RATINGS:
            errors.append(f"ratings.{dimension} must be one of {sorted(RATINGS)}")
    if any(ratings.get(d) not in ("pass", "not_applicable") for d in DIMENSIONS):
        if not str(payload.get("evidence_reference", "")).strip() and not str(payload.get("reviewer_notes", "")).strip():
            errors.append("evidence_reference or reviewer_notes is required for non-pass ratings")
    if payload.get("corrected_form_if_authorized") and not str(payload.get("correction_authority_or_source", "")).strip():
        errors.append("correction_authority_or_source is required when a corrected form is supplied")
    if payload.get("status") not in ("draft_not_submitted", "submitted_for_adjudication"):
        errors.append("status must be draft_not_submitted or submitted_for_adjudication")
    return errors

def summarize(submissions_dir: Path = SUBMISSIONS) -> dict:
    files = sorted(submissions_dir.glob("*.json")) if submissions_dir.exists() else []
    submissions, invalid = [], []
    for path in files:
        try:
            payload = read_json(path)
            errors = validate_submission(payload)
            if errors:
                invalid.append({"file": path.name, "errors": errors})
            else:
                submissions.append(payload)
        except Exception as exc:
            invalid.append({"file": path.name, "errors": [str(exc)]})
    by_review_id: dict[str, list[dict]] = {}
    for submission in submissions:
        by_review_id.setdefault(submission["review_id"], []).append(submission)
    disagreements = []
    for review_id, group in by_review_id.items():
        if len(group) >= 2:
            for dimension in DIMENSIONS:
                values = {s["ratings"][dimension] for s in group}
                if len(values) > 1:
                    disagreements.append({"review_id": review_id, "dimension": dimension, "ratings": sorted(values), "status": "requires_human_adjudication"})
    return {
        "status": "summary_only_not_publication_approval",
        "valid_submission_count": len(submissions),
        "invalid_submission_count": len(invalid),
        "reviewed_item_count": len(by_review_id),
        "items_with_multiple_reviewers": sum(1 for group in by_review_id.values() if len(group) >= 2),
        "disagreements": disagreements,
        "invalid_files": invalid,
        "policy": "No aggregate accuracy score or publication approval is produced. Ratings remain reviewer observations; disagreements require documented adjudication.",
    }

def main() -> None:
    parser = argparse.ArgumentParser(description="Tai Khamti Stage 8 human evaluation workflow")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="Create a separate evaluation queue snapshot")
    init.add_argument("--workflow", type=Path, default=WORKFLOW)
    init.add_argument("--output", type=Path, default=QUEUE)
    form = sub.add_parser("template", help="Create a blank reviewer form for one queue item")
    form.add_argument("--review-id", required=True)
    form.add_argument("--queue", type=Path, default=QUEUE)
    form.add_argument("--output", type=Path, required=True)
    check = sub.add_parser("validate-submission", help="Validate one completed reviewer JSON")
    check.add_argument("--file", type=Path, required=True)
    summary = sub.add_parser("summary", help="Summarize valid submissions and reviewer disagreements")
    summary.add_argument("--directory", type=Path, default=SUBMISSIONS)
    args = parser.parse_args()
    if args.command == "init":
        print(json.dumps(build_queue(args.workflow, args.output), ensure_ascii=False, indent=2))
    elif args.command == "template":
        make_form(args.review_id, args.queue, args.output)
        print(json.dumps({"status": "template_created", "review_id": args.review_id, "output": str(args.output)}, ensure_ascii=False, indent=2))
    elif args.command == "validate-submission":
        payload = read_json(args.file)
        errors = validate_submission(payload)
        print(json.dumps({"status": "passed" if not errors else "failed", "errors": errors, "note": "Validation checks form completeness, not reviewer truthfulness or language accuracy."}, ensure_ascii=False, indent=2))
        if errors:
            raise SystemExit(1)
    elif args.command == "summary":
        print(json.dumps(summarize(args.directory), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
