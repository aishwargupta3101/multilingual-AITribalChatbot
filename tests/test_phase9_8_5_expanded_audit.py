from pathlib import Path
import importlib.util

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run_phase9_8_5_expanded_audit.py"
SPEC = importlib.util.spec_from_file_location("phase985", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

def test_load_registry_from_file_without_executing_module(tmp_path):
    registry_file = tmp_path / "supported_languages.py"
    registry_file.write_text(
        "raise RuntimeError('must not execute')\n"
        "SUPPORTED_LANGUAGES = {'hindi': {'name': 'Hindi', 'translation_status': 'supported', 'indictrans_code': 'hin_Deva'}}\n",
        encoding="utf-8",
    )
    registry = MODULE.load_registry(str(registry_file))
    assert registry["hindi"]["indictrans_code"] == "hin_Deva"

def test_transient_classification():
    assert MODULE.classify([], ["TimeoutError"]) == "BLOCKED_TRANSIENT"

def test_partial_classification():
    assert MODULE.classify(["ok"], ["ValueError"]) == "PARTIAL"

def test_empty_classification():
    assert MODULE.classify([], []) == "NOT_WORKING"

def test_language_limit():
    assert MODULE.MAX_LANGUAGES == 30
    assert MODULE.MAX_REPEATS == 3

def test_registry_filter_excludes_english_and_special_pipelines():
    registry = {
        "english": {"translation_status": "supported", "indictrans_code": "eng_Latn"},
        "hindi": {"translation_status": "supported", "indictrans_code": "hin_Deva"},
        "tai_khamti": {"translation_status": "dedicated_rag"},
        "gondi": {"translation_status": "experimental"},
        "monpa": {"translation_status": "experimental"},
    }
    eligible = {
        k: v for k, v in registry.items()
        if v.get("translation_status") == "supported"
        and v.get("indictrans_code")
        and k not in {"english", "tai_khamti", "gondi"}
    }
    assert list(eligible) == ["hindi"]
