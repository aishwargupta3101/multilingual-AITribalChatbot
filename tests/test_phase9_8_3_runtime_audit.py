import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run_phase9_8_3_audit.py"
SPEC = importlib.util.spec_from_file_location("phase9_8_3_audit", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

def test_default_pairs_are_bounded():
    assert len(MODULE._parse_pairs(None)) == 4
    assert len(MODULE._parse_pairs(None)) <= 8

def test_custom_pairs_parse():
    assert MODULE._parse_pairs("english:hindi,hindi:english") == [
        ("english", "hindi"), ("hindi", "english")
    ]

def test_invalid_pair_rejected():
    try:
        MODULE._parse_pairs("english")
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid pair should be rejected")

def test_more_than_eight_pairs_rejected():
    pairs = ",".join(["english:hindi"] * 9)
    try:
        MODULE._parse_pairs(pairs)
    except ValueError:
        pass
    else:
        raise AssertionError("More than eight pairs should be rejected")

def test_success_is_only_non_empty_output():
    rows = MODULE.run_probe("fake", lambda *_: " नमस्ते ", [("english", "hindi")])
    assert rows[0]["status"] == "WORKING"
    assert rows[0]["output_chars"] > 0
    assert "QUALITY_NOT_VERIFIED" in rows[0]["detail"]

def test_empty_output_is_not_working():
    rows = MODULE.run_probe("fake", lambda *_: " ", [("english", "hindi")])
    assert rows[0]["status"] == "NOT_WORKING"

def test_timeout_is_transient():
    def fail(*_):
        raise TimeoutError("secret or endpoint detail")
    rows = MODULE.run_probe("fake", fail, [("english", "hindi")])
    assert rows[0]["status"] == "BLOCKED_TRANSIENT"
    assert "secret" not in rows[0]["detail"]

def test_provider_error_does_not_expose_message():
    def fail(*_):
        raise RuntimeError("Bearer SECRET-KEY")
    rows = MODULE.run_probe("fake", fail, [("english", "hindi")])
    assert rows[0]["status"] == "PARTIAL"
    assert "SECRET" not in str(rows)
