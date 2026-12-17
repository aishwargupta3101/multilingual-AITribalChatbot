import json

from fastapi.testclient import TestClient
from fastapi import FastAPI

from backend.translation.capability_reporting import (
    build_capability_catalog,
    get_translation_pair_report,
    load_quality_approvals,
)
from backend.translation.capability_router import router


def test_catalog_uses_central_registry_and_does_not_claim_quality():
    result = build_capability_catalog()
    codes = {item["code"] for item in result["languages"]}
    assert "english" in codes
    assert "hindi" in codes
    assert "gondi" in codes
    assert "tai_khamti" in codes
    assert "not guaranteed" in result["capability_note"]


def test_ordinary_pair_has_route_but_no_quality_approval():
    result = get_translation_pair_report("english", "hindi")
    assert result["status"] == "generic_route_configured"
    assert result["quality_validated"] is False
    assert result["quality_evidence"]["status"] == "not_reviewed"


def test_explicit_approval_requires_minimum_samples_reviewer_and_dataset():
    approvals = {
        "english->hindi": {
            "approved": True,
            "reviewed_examples": 35,
            "reviewer": "linguist",
            "dataset_version": "hi-en-v1",
        }
    }
    result = get_translation_pair_report("english", "hindi", approvals)
    assert result["quality_validated"] is True
    assert result["quality_evidence"]["status"] == "approved"


def test_metrics_or_sample_count_without_explicit_approval_do_not_validate():
    approvals = {
        "english->hindi": {
            "approved": False,
            "reviewed_examples": 500,
            "reviewer": "linguist",
            "dataset_version": "v1",
        }
    }
    result = get_translation_pair_report("english", "hindi", approvals)
    assert result["quality_validated"] is False


def test_insufficient_sample_count_does_not_validate():
    approvals = {
        "english->hindi": {
            "approved": True,
            "reviewed_examples": 29,
            "reviewer": "linguist",
            "dataset_version": "v1",
        }
    }
    assert get_translation_pair_report("english", "hindi", approvals)["quality_validated"] is False


def test_gondi_and_tai_khamti_are_not_enabled_as_generic_translation():
    gondi = get_translation_pair_report("english", "gondi")
    tai = get_translation_pair_report("english", "tai_khamti")
    assert gondi["status"] == "not_enabled"
    assert tai["status"] == "not_enabled"
    assert gondi["quality_validated"] is False
    assert tai["quality_validated"] is False


def test_unknown_language_is_unsupported():
    assert get_translation_pair_report("english", "unknown_language")["status"] == "unsupported"


def test_approval_loader_missing_file_returns_empty(tmp_path):
    assert load_quality_approvals(tmp_path / "missing.json") == {}


def test_approval_loader_rejects_non_object(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("[]", encoding="utf-8")
    try:
        load_quality_approvals(path)
    except ValueError as exc:
        assert "JSON object" in str(exc)
    else:
        raise AssertionError("Expected invalid approval manifest to fail")


def test_fastapi_capability_endpoints():
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)

    catalog = client.get("/api/v1/translation/capabilities")
    assert catalog.status_code == 200
    assert "languages" in catalog.json()

    pair = client.get("/api/v1/translation/capabilities/english/hindi")
    assert pair.status_code == 200
    assert pair.json()["quality_validated"] is False
