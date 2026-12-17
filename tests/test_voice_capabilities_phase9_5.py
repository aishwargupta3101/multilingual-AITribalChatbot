def test_voice_capabilities_report_configured_languages_without_quality_claims(monkeypatch):
    from backend.speech import voice_capability_service as module

    monkeypatch.setattr(
        module,
        "stt_languages",
        lambda: {"english", "hindi", "manipuri"},
    )
    monkeypatch.setattr(
        module.TTSService,
        "LANGUAGE_CODES",
        {"english": "en", "hindi": "hi"},
    )
    monkeypatch.setattr(
        module,
        "SUPPORTED_RESPONSE_LANGUAGES",
        {"english", "hindi", "bengali"},
    )

    result = module.VoiceCapabilityService.list_capabilities()
    by_language = {item["language"]: item for item in result["languages"]}

    assert result["success"] is True
    assert result["scope"] == "configuration_only"
    assert by_language["english"]["full_voice_loop_configured"] is True
    assert by_language["manipuri"]["stt"]["configured"] is True
    assert by_language["manipuri"]["tts"]["configured"] is False
    assert by_language["bengali"]["chat_response"]["configured"] is True
    assert all(item["quality_validated"] is False for item in result["languages"])


def test_voice_capability_endpoint_returns_configuration_report():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from backend.speech.voice_capability_router import router

    app = FastAPI()
    app.include_router(router)
    response = TestClient(app).get("/api/v1/voice/capabilities")

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["scope"] == "configuration_only"
    assert isinstance(payload["languages"], list)
