from backend.services.language_runtime_probe import (
    configuration_status,
    result_to_dict,
    run_translation_probe,
)


def test_configuration_status_reports_presence_without_values():
    result = configuration_status("endpoint-id", "secret-value")
    assert result == {
        "endpoint_configured": True,
        "api_key_configured": True,
        "ready_for_runpod_probe": True,
    }
    assert "secret-value" not in repr(result)


def test_configuration_status_handles_missing_values():
    assert configuration_status("", None)["ready_for_runpod_probe"] is False


def test_successful_probe_records_latency_and_output_length():
    result = run_translation_probe(
        provider="mock",
        translate=lambda text, source, target: "translated text",
        text="hello", source_language="english", target_language="hindi",
    )
    assert result.status == "WORKING"
    assert result.output_chars == len("translated text")
    assert result.latency_ms is not None


def test_empty_provider_output_is_not_working():
    result = run_translation_probe(
        provider="mock", translate=lambda *args: "  ",
        text="hello", source_language="english", target_language="hindi",
    )
    assert result.status == "NOT_WORKING"


def test_timeout_is_transient_not_language_failure():
    def timeout(*args):
        raise TimeoutError("sensitive endpoint detail")
    result = run_translation_probe(
        provider="runpod", translate=timeout,
        text="hello", source_language="english", target_language="hindi",
    )
    assert result.status == "BLOCKED_TRANSIENT"
    assert "sensitive endpoint detail" not in result.detail


def test_connection_error_is_transient():
    def unavailable(*args):
        raise ConnectionError("offline")
    result = run_translation_probe(
        provider="runpod", translate=unavailable,
        text="hello", source_language="english", target_language="hindi",
    )
    assert result.status == "BLOCKED_TRANSIENT"


def test_unknown_provider_exception_is_partial_and_sanitized():
    def broken(*args):
        raise RuntimeError("token=secret")
    result = run_translation_probe(
        provider="runpod", translate=broken,
        text="hello", source_language="english", target_language="hindi",
    )
    assert result.status == "PARTIAL"
    assert "secret" not in result.detail


def test_rejects_empty_probe_text():
    try:
        run_translation_probe(
            provider="mock", translate=lambda *args: "ok",
            text=" ", source_language="english", target_language="hindi",
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Expected ValueError")


def test_result_serialization():
    result = run_translation_probe(
        provider="mock", translate=lambda *args: "नमस्ते",
        text="hello", source_language="english", target_language="hindi",
    )
    data = result_to_dict(result)
    assert data["provider"] == "mock"
    assert data["status"] == "WORKING"
