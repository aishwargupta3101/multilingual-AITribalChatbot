import json
from pathlib import Path

import pytest

from backend.services.phase9_8_5_1_reverse_audit import (
    classify_error, load_forward_outputs, run_reverse_probes, summarize_results, write_reports,
)


def make_report(path: Path):
    path.write_text(json.dumps({
        "phase": "9.8.5",
        "results": [
            {"provider": "local_indictrans2", "language": "hindi", "language_name": "Hindi",
             "source_language": "english", "target_language": "hindi", "status": "WORKING",
             "outputs": [{"repeat": 1, "output": "नमस्ते"}, {"repeat": 2, "output": "नमस्ते"}]},
            {"provider": "local_indictrans2", "language": "hindi", "source_language": "hindi",
             "target_language": "english", "status": "PARTIAL", "outputs": []},
        ]
    }), encoding="utf-8")


def test_load_only_successful_forward_outputs(tmp_path):
    p = tmp_path / "input.json"
    make_report(p)
    rows = load_forward_outputs(p)
    assert len(rows) == 2
    assert all(r["target_language"] == "hindi" for r in rows)


def test_reject_wrong_phase(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text('{"phase":"9.8.4","results":[]}', encoding="utf-8")
    with pytest.raises(ValueError):
        load_forward_outputs(p)


def test_reverse_probe_uses_saved_output_and_language_code():
    class Fake:
        def __init__(self): self.calls = []
        def translate(self, text, source, target):
            self.calls.append((text, source, target))
            return "Hello"
    fake = Fake()
    rows = [{"provider":"local_indictrans2", "language":"hindi", "language_name":"Hindi",
             "target_language":"hindi", "forward_repeat":1, "forward_output":"नमस्ते"}]
    result = run_reverse_probes(rows, {"local_indictrans2": fake})
    assert fake.calls == [("नमस्ते", "hindi", "english")]
    assert result[0]["status"] == "WORKING"
    assert result[0]["output"] == "Hello"


def test_empty_output_is_not_working():
    class Fake:
        def translate(self, *args): return " "
    rows = [{"provider":"local_indictrans2", "language":"hindi", "language_name":"Hindi",
             "target_language":"hindi", "forward_repeat":1, "forward_output":"नमस्ते"}]
    assert run_reverse_probes(rows, {"local_indictrans2":Fake()})[0]["status"] == "NOT_WORKING"


def test_transient_error_classification():
    assert classify_error(TimeoutError("request timed out")) == "BLOCKED_TRANSIENT"
    assert classify_error(ValueError("bad language code")) == "PARTIAL"


def test_missing_provider_is_skipped():
    rows = [{"provider":"runpod_indictrans2", "language":"hindi", "language_name":"Hindi",
             "target_language":"hindi", "forward_repeat":1, "forward_output":"नमस्ते"}]
    assert run_reverse_probes(rows, {})[0]["status"] == "SKIPPED_NOT_CONFIGURED"


def test_summary_and_report_files(tmp_path):
    rows = [{"provider":"local_indictrans2","status":"WORKING"}]
    assert summarize_results(rows)["local_indictrans2"]["WORKING"] == 1
    jp, cp = write_reports(rows, tmp_path)
    assert jp.exists() and cp.exists()
    assert json.loads(jp.read_text(encoding="utf-8"))["phase"] == "9.8.5.1"
