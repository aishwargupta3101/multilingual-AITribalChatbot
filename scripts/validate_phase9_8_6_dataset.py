"""Validate human-reviewed Phase 9.8.6 references and export both directions.

This utility is offline-only. It never calls translation providers or edits production code.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Iterable

REQUIRED_COLUMNS = (
    "language_code", "language_name", "context_id", "context_category",
    "english_source", "reference_translation", "reviewer", "review_status",
)
ALLOWED_STATUSES = {"pending", "approved", "rejected"}


def load_rows(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [name for name in REQUIRED_COLUMNS if name not in (reader.fieldnames or [])]
        if missing:
            raise ValueError("Missing required columns: " + ", ".join(missing))
        rows = []
        for row in reader:
            rows.append({key: (value or "").strip() for key, value in row.items() if key})
        return rows


def validate_rows(rows: Iterable[dict[str, str]], require_approved: bool = True) -> list[str]:
    errors: list[str] = []
    seen: set[tuple[str, str]] = set()
    for line, row in enumerate(rows, start=2):
        code = row.get("language_code", "").strip()
        context = row.get("context_id", "").strip()
        key = (code, context)
        if not code or not context:
            errors.append(f"Row {line}: language_code and context_id are required.")
        if key in seen:
            errors.append(f"Row {line}: duplicate language_code/context_id pair: {code}/{context}.")
        seen.add(key)
        for field in ("language_name", "context_category", "english_source"):
            if not row.get(field, "").strip():
                errors.append(f"Row {line}: {field} is required.")
        status = row.get("review_status", "pending").strip().lower()
        if status not in ALLOWED_STATUSES:
            errors.append(f"Row {line}: review_status must be pending, approved, or rejected.")
        if status == "rejected":
            errors.append(f"Row {line}: reference is marked rejected.")
        if require_approved:
            if status != "approved":
                errors.append(f"Row {line}: reference is not approved.")
            if not row.get("reference_translation", "").strip():
                errors.append(f"Row {line}: approved reference_translation is empty.")
            if not row.get("reviewer", "").strip():
                errors.append(f"Row {line}: approved reference requires reviewer.")
    return errors


def build_directional_rows(rows: Iterable[dict[str, str]]) -> list[dict[str, str]]:
    """Return rows in the Phase 9.8.4 evaluator's four-column input schema."""
    output: list[dict[str, str]] = []
    for row in rows:
        code = row["language_code"].strip()
        english = row["english_source"].strip()
        translated = row["reference_translation"].strip()
        output.append({
            "source_language": "english",
            "target_language": code,
            "source_text": english,
            "reference_translation": translated,
        })
        output.append({
            "source_language": code,
            "target_language": "english",
            "source_text": translated,
            "reference_translation": english,
        })
    return output


def write_directional_csv(rows: list[dict[str, str]], destination: str | Path) -> None:
    columns = ["source_language", "target_language", "source_text", "reference_translation"]
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Completed human-reference CSV")
    parser.add_argument("--output", default="reports/language_capability_audit/phase9_8_6_directional_eval.csv")
    parser.add_argument("--allow-pending", action="store_true",
                        help="Validate structure only; do not export evaluation rows.")
    args = parser.parse_args()
    rows = load_rows(args.input)
    errors = validate_rows(rows, require_approved=not args.allow_pending)
    if errors:
        print(f"Validation failed with {len(errors)} issue(s):")
        for error in errors[:100]:
            print(f"- {error}")
        return 2
    if args.allow_pending:
        print(f"Template structure valid: {len(rows)} rows. No evaluation CSV exported.")
        return 0
    directional = build_directional_rows(rows)
    write_directional_csv(directional, args.output)
    print(f"Approved references: {len(rows)}")
    print(f"Directional evaluation rows: {len(directional)}")
    print(f"Saved: {args.output}")
    print("Each approved reference produces one English-to-language and one language-to-English row.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
