import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run_phase9_8_master_audit.py"
spec = importlib.util.spec_from_file_location("phase9_8_master_audit", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def test_registry_eligibility_excludes_special_languages():
    registry = {
        "english": {"translation_status": "supported", "indictrans_code": "eng"},
        "hindi": {"translation_status": "supported", "indictrans_code": "hin", "name": "Hindi"},
        "tai_khamti": {"translation_status": "supported", "indictrans_code": "x"},
        "gondi": {"translation_status": "supported", "indictrans_code": "x"},
        "draft": {"translation_status": "experimental", "indictrans_code": "x"},
    }
    selected = module.eligible_languages(registry)
    assert list(selected) == ["hindi"]

def test_probe_runs_reverse_only_from_successful_forward_output():
    calls = []
    def translate(text, source, target):
        calls.append((text, source, target))
        return "नमस्ते" if target == "hindi" else "Hello"
    result = module._probe(translate, "local", "hindi", "Hindi", "Hello", 2)
    assert len([r for r in result if r["source_language"] == "english"]) == 1
    reverse = [r for r in result if r["source_language"] == "hindi"]
    assert len(reverse) == 2
    assert all(r["status"] == "WORKING" for r in result)
    assert calls[0] == ("Hello", "english", "hindi")
    assert calls[-1][1:] == ("hindi", "english")

def test_empty_forward_marks_reverse_no_forward_output():
    def translate(text, source, target):
        return ""
    result = module._probe(translate, "local", "hindi", "Hindi", "Hello", 2)
    reverse = [r for r in result if r["source_language"] == "hindi"]
    assert len(reverse) == 1
    assert reverse[0]["errors"][0]["error_type"] == "NO_FORWARD_OUTPUT"

def test_reference_rows_are_directional():
    rows = [{"language_code":"hindi","english_source":"Hello",
             "reference_translation":"नमस्ते", "reviewer":"reviewer", "review_status":"approved"}]
    directional = module.build_directional_rows(rows)
    assert len(directional) == 2
    assert directional[0]["source_language"] == "english"
    assert directional[1]["source_language"] == "hindi"

def test_dry_run_with_pending_template(tmp_path):
    import shutil
    project = tmp_path
    (project / "scripts").mkdir()
    (project / "backend" / "translation").mkdir(parents=True)
    (project / "backend" / "translation" / "supported_languages.py").write_text(
        "SUPPORTED_LANGUAGES = {'hindi': {'name':'Hindi','translation_status':'supported','indictrans_code':'hin'}}",
        encoding="utf-8")
    template = project / "pending.csv"
    template.write_text(
        "language_code,language_name,context_id,context_category,english_source,reference_translation,reviewer,review_status\n"
        "hindi,Hindi,greeting,Greeting,Hello,,,pending\n", encoding="utf-8")
    old_root = module.ROOT
    try:
        module.ROOT = project
        assert module.main(["--input", str(template)]) == 0
    finally:
        module.ROOT = old_root
