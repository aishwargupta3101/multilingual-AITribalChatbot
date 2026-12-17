from backend.services.language_capability_audit import (
    build_language_capability_matrix,
    classify_probe_result,
    summarize_probe_statuses,
    render_markdown_report,
)

def test_matrix_keeps_configured_and_runtime_status_separate():
    registry = {
        "english": {"name": "English", "translation_status": "supported"},
        "monpa": {"name": "Monpa", "translation_status": "experimental"},
        "tai_khamti": {"name": "Tai Khamti", "translation_status": "dedicated_rag"},
        "gondi": {"name": "Gondi", "translation_status": "experimental"},
    }
    rows = build_language_capability_matrix(
        registry,
        {"english"},
        {"english": "gtts:en"},
        {"english": "vector_db/english"},
    )
    by_code = {row["language"]: row for row in rows}
    assert len(rows) == 4
    assert by_code["english"]["translation_route"] == "configured_generic_translation"
    assert by_code["english"]["tts_route"] == "configured:gtts:en"
    assert by_code["monpa"]["translation_route"] == "not_in_translation_service_allowlist"
    assert by_code["tai_khamti"]["chat_route"] == "dedicated_tai_khamti_rag"
    assert by_code["tai_khamti"]["translation_route"] == "dedicated_rag_not_generic_translation"
    assert by_code["gondi"]["runtime_chat_status"] == "NOT_TESTED"
    assert all(row["overall_status"] == "CONFIGURED_UNVERIFIED" for row in rows)

def test_success_requires_nonempty_output():
    assert classify_probe_result(succeeded=True, output_text="नमस्ते") == "WORKING"
    assert classify_probe_result(succeeded=True, output_text="  ", error_kind="empty_output") == "NOT_WORKING"

def test_transient_provider_failures_are_not_unsupported():
    for kind in ("provider_unavailable", "timeout", "rate_limited", "model_not_loaded"):
        assert classify_probe_result(succeeded=False, error_kind=kind) == "BLOCKED_TRANSIENT"

def test_explicit_unsupported_and_invalid_output_are_not_working():
    assert classify_probe_result(succeeded=False, error_kind="unsupported_language") == "NOT_WORKING"
    assert classify_probe_result(succeeded=False, error_kind="invalid_output") == "NOT_WORKING"

def test_unknown_failure_is_partial_not_automatically_unsupported():
    assert classify_probe_result(succeeded=False, error_kind="unknown") == "PARTIAL"

def test_status_aggregation():
    assert summarize_probe_statuses(["WORKING", "WORKING"]) == "WORKING"
    assert summarize_probe_statuses(["WORKING", "NOT_WORKING"]) == "PARTIAL"
    assert summarize_probe_statuses(["BLOCKED_TRANSIENT", "BLOCKED_TRANSIENT"]) == "BLOCKED_TRANSIENT"
    assert summarize_probe_statuses(["NOT_WORKING", "NOT_WORKING"]) == "NOT_WORKING"
    assert summarize_probe_statuses([]) == "NOT_TESTED"

def test_report_discloses_static_only_scope():
    report = render_markdown_report([{
        "language": "english",
        "registry_status": "supported",
        "chat_route": "general_chat_with_translation",
        "translation_route": "configured_generic_translation",
        "tts_route": "configured:gtts:en",
        "overall_status": "CONFIGURED_UNVERIFIED",
    }])
    assert "static configuration inspection only" in report
    assert "Do not remove or hide a language" in report
