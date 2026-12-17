import csv
from pathlib import Path

from scripts.validate_phase9_8_6_dataset import (
    build_directional_rows, load_rows, validate_rows, write_directional_csv
)


def test_template_has_125_rows_and_expected_language_coverage():
    path = Path("data/phase9_8_6_human_reference_template.csv")
    rows = load_rows(path)
    assert len(rows) == 125
    assert len({row["language_code"] for row in rows}) == 25
    assert all(row["review_status"] == "pending" for row in rows)


def test_pending_rows_are_not_approved():
    rows = [{
        "language_code": "hindi", "language_name": "Hindi", "context_id": "greeting",
        "context_category": "Everyday greeting", "english_source": "Good morning.",
        "reference_translation": "", "reviewer": "", "review_status": "pending"
    }]
    errors = validate_rows(rows, require_approved=True)
    assert any("not approved" in error for error in errors)


def test_approved_reference_creates_both_directions():
    rows = [{
        "language_code": "hindi", "language_name": "Hindi", "context_id": "greeting",
        "context_category": "Everyday greeting", "english_source": "Good morning.",
        "reference_translation": "सुप्रभात।", "reviewer": "Fluent reviewer",
        "review_status": "approved"
    }]
    assert validate_rows(rows) == []
    directional = build_directional_rows(rows)
    assert len(directional) == 2
    assert directional[0]["source_language"] == "english"
    assert directional[0]["target_language"] == "hindi"
    assert directional[1]["source_language"] == "hindi"
    assert directional[1]["target_language"] == "english"
    assert directional[1]["source_text"] == "सुप्रभात।"


def test_duplicate_language_context_is_rejected():
    row = {
        "language_code": "hindi", "language_name": "Hindi", "context_id": "greeting",
        "context_category": "Greeting", "english_source": "Good morning.",
        "reference_translation": "सुप्रभात।", "reviewer": "Reviewer",
        "review_status": "approved"
    }
    assert any("duplicate" in error for error in validate_rows([row, row]))


def test_export_uses_phase_9_8_4_schema(tmp_path):
    rows = [{
        "language_code": "hindi", "language_name": "Hindi", "context_id": "greeting",
        "context_category": "Greeting", "english_source": "Good morning.",
        "reference_translation": "सुप्रभात।", "reviewer": "Reviewer",
        "review_status": "approved"
    }]
    out = tmp_path / "directional.csv"
    write_directional_csv(build_directional_rows(rows), out)
    with out.open(encoding="utf-8-sig", newline="") as handle:
        data = list(csv.DictReader(handle))
    assert len(data) == 2
    assert list(data[0]) == ["source_language", "target_language", "source_text", "reference_translation"]
