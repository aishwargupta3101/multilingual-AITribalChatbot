"""Validate Stage 2 Tai Khamti reference-seed datasets without changing project data."""
from __future__ import annotations
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
SOURCES_FILE = BASE_DIR / "tai_khamti_stage2_sources.json"
DATASETS = {
    "language": BASE_DIR / "datasets" / "tai_khamti_language_reference_seed.json",
    "heritage": BASE_DIR / "datasets" / "tai_khamti_heritage_reference_seed.json",
}
REQUIRED = {"record_id", "record_type", "category", "question_en", "answer_en", "source_id", "source_url", "translation_status", "tai_khamti_answer", "native_review_status", "commercial_use_allowed"}

def _load(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)

def validate():
    errors=[]; warnings=[]
    if not SOURCES_FILE.exists():
        return {"status":"failed","errors":[f"Missing source registry: {SOURCES_FILE.name}"],"warnings":[]}
    sources=_load(SOURCES_FILE).get("sources", [])
    source_ids=[s.get("source_id") for s in sources]
    if len(source_ids)!=len(set(source_ids)):
        errors.append("Duplicate source_id values")
    source_map={s.get("source_id"):s for s in sources}
    all_ids=[]; counts={}
    for kind,path in DATASETS.items():
        if not path.exists():
            errors.append(f"Missing {kind} dataset: {path.name}"); continue
        payload=_load(path); records=payload.get("records", [])
        counts[kind]=len(records)
        if payload.get("dataset_status")!="research_seed_not_production_ready":
            errors.append(f"{path.name}: dataset_status must remain research_seed_not_production_ready")
        for i,record in enumerate(records):
            prefix=f"{path.name}[{i}]"
            missing=REQUIRED-record.keys()
            if missing: errors.append(f"{prefix}: missing fields {sorted(missing)}"); continue
            rid=record["record_id"]; all_ids.append(rid)
            if not record["question_en"].strip() or not record["answer_en"].strip():
                errors.append(f"{prefix}: English question/answer cannot be empty")
            if record["source_id"] not in source_map:
                errors.append(f"{prefix}: unknown source_id {record['source_id']}")
            if record["translation_status"]!="not_translated" or record["tai_khamti_answer"] is not None:
                errors.append(f"{prefix}: seed translations must remain blank until reviewed")
            if record["native_review_status"]!="not_reviewed":
                errors.append(f"{prefix}: must not claim native-speaker review")
            if record["commercial_use_allowed"] is not False:
                errors.append(f"{prefix}: commercial use must remain disabled")
            if record.get("source_url") != source_map.get(record["source_id"],{}).get("url"):
                errors.append(f"{prefix}: source_url does not match source registry")
    if len(all_ids)!=len(set(all_ids)):
        errors.append("Duplicate record_id values across Stage 2 datasets")
    # Explicitly prevent the 2017 phonemic counts and 2023 teaching/script counts from being conflated.
    lang_path=DATASETS["language"]
    if lang_path.exists():
        records=_load(lang_path).get("records", [])
        kinds={r.get("inventory_kind") for r in records if r.get("inventory_kind")}
        if "phonemic_inventory" not in kinds or "orthographic_teaching_inventory" not in kinds:
            errors.append("Both phonemic and orthographic/teaching inventories must remain separately labelled")
    if not errors:
        warnings.append("Reference facts are source-attributed paraphrases, not a complete grammar, dictionary, or cultural knowledge base.")
        warnings.append("No Tai Khamti translations have been generated or marked native-speaker verified.")
        warnings.append("Commercial use remains disabled pending item-level rights review and community approval.")
    return {"status":"passed" if not errors else "failed","source_count":len(sources),"dataset_counts":counts,"record_count":len(all_ids),"errors":errors,"warnings":warnings}

if __name__ == "__main__":
    print(json.dumps(validate(),ensure_ascii=False,indent=2))
