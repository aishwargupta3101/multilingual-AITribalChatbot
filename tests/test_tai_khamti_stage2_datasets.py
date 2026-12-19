import json
from pathlib import Path
from data.tai_khamti.validate_tai_khamti_stage2 import validate, DATASETS, SOURCES_FILE

def test_stage2_seed_validator_passes():
    result=validate()
    assert result["status"]=="passed", result
    assert result["source_count"]==5
    assert result["record_count"]==11

def test_all_seed_records_have_sources_and_no_unverified_translation():
    sources={s["source_id"] for s in json.loads(SOURCES_FILE.read_text(encoding="utf-8"))["sources"]}
    for path in DATASETS.values():
        for record in json.loads(path.read_text(encoding="utf-8"))["records"]:
            assert record["source_id"] in sources
            assert record["tai_khamti_answer"] is None
            assert record["translation_status"]=="not_translated"
            assert record["native_review_status"]=="not_reviewed"

def test_commercial_use_is_disabled_for_all_seed_records():
    for path in DATASETS.values():
        for record in json.loads(path.read_text(encoding="utf-8"))["records"]:
            assert record["commercial_use_allowed"] is False

def test_phonemic_and_teaching_inventories_are_not_conflated():
    records=json.loads(DATASETS["language"].read_text(encoding="utf-8"))["records"]
    by_id={r["record_id"]:r for r in records}
    assert by_id["kht_lang_0002"]["inventory_kind"]=="phonemic_inventory"
    assert by_id["kht_lang_0005"]["inventory_kind"]=="orthographic_teaching_inventory"
    assert by_id["kht_lang_0002"]["reported_count"]==17
    assert by_id["kht_lang_0005"]["reported_consonants"]==33

def test_existing_datasets_are_not_overwritten():
    # The Stage 2 patch creates new files only; legacy source datasets are not targets here.
    assert all("TAI_KHAMTI_500.json" not in str(p) and "tribal_knowledge_phase2_4.json" not in str(p) for p in DATASETS.values())
