import json
from data.tai_khamti.validate_tai_khamti_stage3 import validate, SEED, LEXICON
def test_stage3_validator_passes():
    result=validate(); assert result["status"]=="passed", result
def test_phoneme_inventory_counts_match_2017_india_study():
    data=json.loads(SEED.read_text(encoding="utf-8")); assert data["counts"]=={"consonant_phonemes":17,"vowel_phonemes":10,"tone_phonemes":6}
def test_script_and_romanization_are_not_fabricated():
    data=json.loads(SEED.read_text(encoding="utf-8"))
    for row in data["records"]:
        if row["entry_type"] in ("consonant_phoneme","vowel_phoneme"):
            assert row["native_script_form"] is None and row["romanization"] is None
        if row["entry_type"]=="tone_phoneme":
            assert row["native_script_tone_mark"] is None and row["romanization_tone_mark"] is None
def test_all_entries_have_source_and_restricted_rights():
    data=json.loads(SEED.read_text(encoding="utf-8"))
    assert all(r["source_id"]=="kingkham_tai_khamti_phonology_2017" and r["commercial_use_allowed"] is False for r in data["records"])
def test_lexicon_is_empty_template_not_fake_training_data():
    data=json.loads(LEXICON.read_text(encoding="utf-8")); assert data["records"]==[]
