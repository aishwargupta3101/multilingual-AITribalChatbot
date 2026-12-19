"""Validate Stage 4 lexicon/lesson schemas and grammar research cards."""
from __future__ import annotations
import json
from pathlib import Path
BASE = Path(__file__).resolve().parent
DATA = BASE / "datasets"
GRAMMAR = DATA / "tai_khamti_grammar_research_cards.json"
LEXICON = DATA / "tai_khamti_lexicon_entry_schema.json"
LESSON = DATA / "tai_khamti_lesson_schema.json"
REQUIRED_REVIEW = {"not_reviewed", "pending_review"}

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def validate():
    errors, warnings = [], []
    for path in (GRAMMAR, LEXICON, LESSON):
        if not path.exists(): errors.append(f"Missing required file: {path.name}")
    if errors: return {"status": "failed", "errors": errors, "warnings": warnings}
    grammar, lexicon, lesson = load(GRAMMAR), load(LEXICON), load(LESSON)
    sources = {s.get("source_id"): s for s in grammar.get("sources", [])}
    cards = grammar.get("records", [])
    ids = [c.get("card_id") for c in cards]
    if len(ids) != len(set(ids)): errors.append("Duplicate grammar card IDs")
    for card in cards:
        if card.get("source_id") not in sources: errors.append(f"Unknown grammar source: {card.get('source_id')}")
        if card.get("native_review_status") not in REQUIRED_REVIEW: errors.append(f"Grammar card must remain unreviewed: {card.get('card_id')}")
        if card.get("commercial_use_allowed") is not False: errors.append(f"Commercial use must remain disabled: {card.get('card_id')}")
        for field in ("native_script_example", "romanization_example", "english_gloss"):
            if card.get(field) is not None: errors.append(f"Unverified example populated in {card.get('card_id')}: {field}")
    if lexicon.get("records") != []: errors.append("Lexicon schema must not contain unreviewed training records")
    if lesson.get("status") != "schema_only_no_lessons_published": errors.append("Lesson schema must remain unpublished")
    if lexicon.get("status") != "schema_only_no_lexical_training_records": errors.append("Lexicon must remain schema-only")
    if grammar.get("dataset_status") != "research_cards_pending_expert_review_not_training_data": errors.append("Grammar cards must remain research-only")
    if grammar.get("policy", {}).get("myanmar_varieties_separate") is not True: errors.append("Myanmar variety separation policy missing")
    warnings.extend([
        "Grammar cards are paraphrased research leads, not final learner rules.",
        "The –mài analysis requires confirmation for the India variety before teaching use.",
        "Lexicon and lesson schemas contain no fabricated words, examples, or translations.",
        "The 500-row phrasebook review queue is generated separately and is not approved training data.",
        "Native-speaker review, consent, item-level rights, and commercial permission remain outstanding."
    ])
    return {"status": "passed" if not errors else "failed", "grammar_card_count": len(cards), "source_count": len(sources), "lexicon_record_count": len(lexicon.get("records", [])), "lesson_status": lesson.get("status"), "errors": errors, "warnings": warnings}

if __name__ == "__main__": print(json.dumps(validate(), ensure_ascii=False, indent=2))
