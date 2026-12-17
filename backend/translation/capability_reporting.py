"""Read-only translation capability and quality-evidence reporting.

This module describes configured routes. It does not run translation inference
or claim that a configured model has acceptable real-world quality.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from backend.translation.translation_quality import (
    normalize_language,
    translation_pair_capability,
)
from backend.translation.supported_languages import SUPPORTED_LANGUAGES


def _approval_for_pair(
    source: str,
    target: str,
    approvals: Mapping[str, Any] | None,
    *,
    minimum_reviewed_examples: int = 30,
) -> dict[str, Any]:
    """Require explicit human sign-off; metrics alone never approve a pair."""
    approvals = approvals or {}
    pair_key = f"{source}->{target}"
    record = approvals.get(pair_key)

    if not isinstance(record, dict):
        return {
            "status": "not_reviewed",
            "quality_validated": False,
            "reviewed_examples": 0,
            "reviewer": None,
            "dataset_version": None,
            "reason": "No explicit human approval record exists for this direction.",
        }

    reviewed_examples = record.get("reviewed_examples", 0)
    reviewer = record.get("reviewer")
    dataset_version = record.get("dataset_version")
    approved = record.get("approved") is True
    sufficient = (
        isinstance(reviewed_examples, int)
        and not isinstance(reviewed_examples, bool)
        and reviewed_examples >= minimum_reviewed_examples
    )
    complete = bool(reviewer and dataset_version)

    validated = approved and sufficient and complete
    return {
        "status": "approved" if validated else "review_required",
        "quality_validated": validated,
        "reviewed_examples": reviewed_examples if isinstance(reviewed_examples, int) else 0,
        "reviewer": reviewer,
        "dataset_version": dataset_version,
        "reason": (
            "Explicit reviewer approval and minimum sample threshold recorded."
            if validated else
            "Approval requires approved=true, reviewer, dataset_version, and at least "
            f"{minimum_reviewed_examples} reviewed examples."
        ),
    }


def get_translation_pair_report(
    source_language: str,
    target_language: str,
    approvals: Mapping[str, Any] | None = None,
    *,
    minimum_reviewed_examples: int = 30,
) -> dict[str, Any]:
    source = normalize_language(source_language)
    target = normalize_language(target_language)
    capability = translation_pair_capability(source, target)

    evidence = _approval_for_pair(
        source,
        target,
        approvals,
        minimum_reviewed_examples=minimum_reviewed_examples,
    )
    if capability["status"] in {"unsupported", "not_enabled", "no_translation_needed"}:
        evidence = {
            **evidence,
            "status": "not_applicable" if capability["status"] == "no_translation_needed" else "not_eligible",
            "quality_validated": False,
            "reason": capability["reason"],
        }

    return {
        **capability,
        "quality_validated": evidence["quality_validated"],
        "quality_evidence": evidence,
    }

def build_capability_catalog(
    approvals: Mapping[str, Any] | None = None,
    *,
    minimum_reviewed_examples: int = 30,
) -> dict[str, Any]:
    languages = []
    for code, metadata in SUPPORTED_LANGUAGES.items():
        languages.append({
            "code": code,
            "name": metadata.get("name", code.replace("_", " ").title()),
            "translation_status": metadata.get("translation_status", "unspecified"),
            "nllb_code": metadata.get("code"),
            "indictrans_code": metadata.get("indictrans_code"),
        })
    return {
        "languages": languages,
        "capability_note": (
            "Language entries describe registry configuration, not guaranteed "
            "model availability, inference success, or translation quality."
        ),
        "pair_check_endpoint": "/api/v1/translation/capabilities/{source_language}/{target_language}",
        "minimum_reviewed_examples_for_approval": minimum_reviewed_examples,
    }


def load_quality_approvals(path: str | Path | None = None) -> dict[str, Any]:
    """Load optional local human sign-off manifest; missing file means no approvals."""
    if path is None:
        path = Path(__file__).resolve().parents[2] / "data" / "translation_quality_approvals.json"
    file_path = Path(path)
    if not file_path.exists():
        return {}
    with file_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError("Translation quality approvals file must contain a JSON object.")
    return payload
