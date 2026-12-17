import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run_phase9_8_4_evaluation.py"
SPEC = importlib.util.spec_from_file_location("phase9_8_4_eval", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_bleu_identical_sentence_high():
    assert MODULE.sentence_bleu("hello world", "hello world") > 90


def test_chrf_identical_sentence_high():
    assert MODULE.sentence_chrf("नमस्ते दुनिया", "नमस्ते दुनिया") > 90


def test_metrics_empty_hypothesis_zero():
    assert MODULE.sentence_bleu("hello", "") == 0
    assert MODULE.sentence_chrf("hello", "") == 0


def test_reference_csv_requires_columns(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("source_language,target_language\nenglish,hindi\n", encoding="utf-8")
    try:
        MODULE.load_reference_csv(p)
    except ValueError as exc:
        assert "missing columns" in str(exc)
    else:
        raise AssertionError("Missing columns should fail")


def test_reference_csv_loads_valid_rows(tmp_path):
    p = tmp_path / "ok.csv"
    p.write_text(
        "source_language,target_language,source_text,reference_translation\n"
        "english,hindi,Good morning,सुप्रभात\n",
        encoding="utf-8",
    )
    rows = MODULE.load_reference_csv(p)
    assert len(rows) == 1
    assert rows[0]["target_language"] == "hindi"


def test_blank_reference_row_rejected(tmp_path):
    p = tmp_path / "blank.csv"
    p.write_text(
        "source_language,target_language,source_text,reference_translation\n"
        "english,hindi,,सुप्रभात\n",
        encoding="utf-8",
    )
    try:
        MODULE.load_reference_csv(p)
    except ValueError:
        pass
    else:
        raise AssertionError("Blank row should fail")


def test_repeated_evaluation_aggregates_results():
    calls = {"n": 0}
    def fake(text, source, target):
        calls["n"] += 1
        return "नमस्ते"
    rows = [{
        "source_language": "english",
        "target_language": "hindi",
        "source_text": "hello",
        "reference_translation": "नमस्ते",
    }]
    result = MODULE.run_evaluation(rows, {"fake_provider": fake}, repeats=3)
    assert calls["n"] == 3
    assert result[0]["success_count"] == 3
    assert result[0]["latency_median_ms"] is not None


def test_provider_exception_is_captured_without_message():
    def fail(*_):
        raise RuntimeError("Bearer SECRET")
    rows = [{
        "source_language": "english",
        "target_language": "hindi",
        "source_text": "hello",
        "reference_translation": "नमस्ते",
    }]
    result = MODULE.run_evaluation(rows, {"fake_provider": fail}, repeats=1)
    assert result[0]["success_count"] == 0
    assert "SECRET" not in str(result)
