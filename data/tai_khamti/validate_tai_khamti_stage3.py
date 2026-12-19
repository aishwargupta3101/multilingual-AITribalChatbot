"""Read-only validation for Stage 3 Tai Khamti phonology seed."""
from __future__ import annotations
import json
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent
SEED = BASE_DIR / "datasets" / "tai_khamti_phonology_inventory_seed.json"
LEXICON = BASE_DIR / "datasets" / "tai_khamti_lexicon_template.json"
STAGE2_SOURCES = BASE_DIR / "tai_khamti_stage2_sources.json"
EXPECTED = {"consonant_phoneme": 17, "vowel_phoneme": 10, "tone_phoneme": 6}
def load(path):
    with path.open(encoding="utf-8") as f: return json.load(f)
def validate():
    errors=[]; warnings=[]
    for path in (SEED, LEXICON, STAGE2_SOURCES):
        if not path.exists(): errors.append(f"Missing required file: {path.name}")
    if errors: return {"status":"failed","errors":errors,"warnings":warnings}
    seed=load(SEED); sources=load(STAGE2_SOURCES).get("sources",[])
    source_map={s.get("source_id"):s for s in sources}
    records=seed.get("records",[])
    counts={kind:sum(r.get("entry_type")==kind for r in records) for kind in EXPECTED}
    if seed.get("dataset_status") != "research_seed_not_production_ready": errors.append("Seed must remain research_seed_not_production_ready")
    if seed.get("inventory_scope") != "phonemic_inventory_not_grapheme_or_teaching_inventory": errors.append("Phonemic inventory scope must remain explicit")
    if counts != EXPECTED: errors.append(f"Unexpected phoneme counts: {counts}")
    ids=[r.get("entry_id") for r in records]
    if len(ids)!=len(set(ids)): errors.append("Duplicate entry_id values")
    for r in records:
        if r.get("source_id") not in source_map: errors.append(f"Unknown source: {r.get('source_id')}")
        if r.get("source_url") != source_map.get(r.get("source_id"),{}).get("url"): errors.append(f"Source URL mismatch: {r.get('entry_id')}")
        if r.get("native_review_status") != "not_reviewed": errors.append(f"Unapproved native review status: {r.get('entry_id')}")
        if r.get("commercial_use_allowed") is not False: errors.append(f"Commercial use must remain disabled: {r.get('entry_id')}")
        if r.get("entry_type") in ("consonant_phoneme","vowel_phoneme") and (r.get("native_script_form") is not None or r.get("romanization") is not None): errors.append(f"Unverified script/romanization populated: {r.get('entry_id')}")
        if r.get("entry_type")=="tone_phoneme" and (r.get("native_script_tone_mark") is not None or r.get("romanization_tone_mark") is not None): errors.append(f"Unverified tone marks populated: {r.get('entry_id')}")
    lex=load(LEXICON)
    if lex.get("records") != []: errors.append("Lexicon template must remain empty until reviewed entries are available")
    warnings += ["IPA symbols are research representations, not Tai Khamti script characters or a Romanization standard.","The 2017 study's six-tone phonemic analysis must not be conflated with the 2023 report's nine-tone teaching/script inventory.","No lexical words, example sentences, script mappings, audio, or translations have been invented.","Native-speaker review, textbook orthography comparison, consent and rights review are still required."]
    return {"status":"passed" if not errors else "failed","record_count":len(records),"counts":counts,"source_count":len(sources),"errors":errors,"warnings":warnings}
if __name__ == "__main__": print(json.dumps(validate(),ensure_ascii=False,indent=2))
