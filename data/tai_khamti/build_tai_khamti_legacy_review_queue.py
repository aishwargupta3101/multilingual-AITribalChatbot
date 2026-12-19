"""Create a separate review queue from the existing 500-row phrasebook.

This script never edits the source phrasebook and does not create approved training data.
Run from the project root:
  python -m data.tai_khamti.build_tai_khamti_legacy_review_queue
"""
from __future__ import annotations
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
SOURCE = BASE / "datasets" / "TAI_KHAMTI_500.json"
OUTPUT = BASE / "datasets" / "tai_khamti_legacy_phrasebook_review_queue.json"


def build_queue() -> dict:
    if not SOURCE.exists():
        raise FileNotFoundError(f"Required existing phrasebook not found: {SOURCE}")
    rows = json.loads(SOURCE.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError("TAI_KHAMTI_500.json must contain a JSON list")
    queue = []
    for row in rows:
        queue.append({
            "review_id": f"legacy_phrase_{row.get('id')}",
            "legacy_record_id": row.get("id"),
            "category": row.get("category"),
            "english_source": row.get("english"),
            "native_script_candidate": row.get("tai_khamti"),
            "romanization_candidate": row.get("transliteration"),
            "romanization_system": None,
            "source_id": "internal_legacy_phrasebook",
            "variety": "unknown_requires_locality_confirmation",
            "meaning_review_status": "not_reviewed",
            "script_review_status": "not_reviewed",
            "romanization_review_status": "system_unknown",
            "native_speaker_review_status": "not_reviewed",
            "speaker_consent_reference": None,
            "commercial_use_allowed": False,
            "publication_status": "review_queue_only_not_for_rag"
        })
    result = {
        "dataset_id": "tai_khamti_legacy_phrasebook_review_queue_v1",
        "status": "review_queue_only_not_training_data",
        "source_file": "datasets/TAI_KHAMTI_500.json",
        "source_record_count": len(rows),
        "review_record_count": len(queue),
        "records": queue,
        "policy": "This is a separate copy for human review. The original phrasebook is not modified. No row is considered verified or approved for commercial use."
    }
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    result = build_queue()
    print(json.dumps({k: v for k, v in result.items() if k != "records"}, ensure_ascii=False, indent=2))
