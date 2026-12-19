"""Read-only validation for Tai Khamti source and dataset governance metadata."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).parent
REGISTRY_FILE = BASE_DIR / "tai_khamti_source_registry.json"
MANIFEST_FILE = BASE_DIR / "tai_khamti_dataset_manifest.json"


def _load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def validate_registry(registry: dict) -> list[str]:
    errors: list[str] = []
    sources = registry.get("sources")
    if not isinstance(sources, list):
        return ["Registry 'sources' must be a list."]
    seen: set[str] = set()
    required = {"source_id", "name", "url", "access_status", "license_status", "ingestion_status", "commercial_use_allowed"}
    for position, source in enumerate(sources):
        if not isinstance(source, dict):
            errors.append(f"Source at position {position} must be an object.")
            continue
        missing = required - source.keys()
        if missing:
            errors.append(f"Source at position {position} missing: {', '.join(sorted(missing))}.")
        source_id = source.get("source_id")
        if not source_id:
            errors.append(f"Source at position {position} has no source_id.")
        elif source_id in seen:
            errors.append(f"Duplicate source_id: {source_id}.")
        else:
            seen.add(source_id)
        if source.get("ingestion_status") != "approved" and source.get("commercial_use_allowed") is True:
            errors.append(f"Source {source_id} cannot allow commercial use while ingestion is not approved.")
    return errors


def validate_manifest(manifest: dict, registry: dict) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    registry_ids = {item.get("source_id") for item in registry.get("sources", []) if isinstance(item, dict)}
    datasets = manifest.get("datasets")
    if not isinstance(datasets, list):
        return ["Manifest 'datasets' must be a list."], warnings
    seen_dataset_ids: set[str] = set()
    seen_record_ids: set[str] = set()
    for entry in datasets:
        dataset_id = entry.get("dataset_id", "<unknown>")
        if dataset_id in seen_dataset_ids:
            errors.append(f"Duplicate dataset_id: {dataset_id}.")
        seen_dataset_ids.add(dataset_id)
        if entry.get("source_id") not in registry_ids:
            errors.append(f"Dataset {dataset_id} references an unknown source_id.")
        path = BASE_DIR / entry.get("path", "")
        if not path.is_file():
            errors.append(f"Dataset file missing: {entry.get('path')}.")
            continue
        try:
            records = _load_json(path)
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"Cannot read {entry.get('path')}: {exc}.")
            continue
        if not isinstance(records, list):
            errors.append(f"Dataset {dataset_id} must contain a JSON list.")
            continue
        expected = entry.get("expected_records")
        if expected is not None and len(records) != expected:
            warnings.append(f"Dataset {dataset_id}: expected {expected} records, found {len(records)}.")
        for row_number, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                errors.append(f"Dataset {dataset_id}, row {row_number}: record must be an object.")
                continue
            record_id = str(record.get("id") or f"{entry.get('generated_id_prefix', '')}{row_number}").strip()
            if not record_id:
                errors.append(f"Dataset {dataset_id}, row {row_number}: missing id.")
            elif record_id in seen_record_ids:
                errors.append(f"Duplicate record id across datasets: {record_id}.")
            else:
                seen_record_ids.add(record_id)
            if not record.get("category"):
                warnings.append(f"Dataset {dataset_id}, row {row_number}: category is empty.")
            if entry.get("review_status") != "verified_by_native_speaker":
                # This is intentional governance metadata, not a data failure.
                pass
    return errors, warnings


def run_validation() -> dict:
    registry = _load_json(REGISTRY_FILE)
    manifest = _load_json(MANIFEST_FILE)
    errors = validate_registry(registry)
    manifest_errors, warnings = validate_manifest(manifest, registry)
    errors.extend(manifest_errors)
    result = {
        "status": "passed" if not errors else "failed",
        "source_count": len(registry.get("sources", [])),
        "dataset_count": len(manifest.get("datasets", [])),
        "errors": errors,
        "warnings": warnings,
        "note": "This validates metadata and local dataset structure only. It does not verify translation quality, cultural accuracy, speaker consent, or legal rights."
    }
    return result


if __name__ == "__main__":
    report = run_validation()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["status"] == "passed" else 1)
