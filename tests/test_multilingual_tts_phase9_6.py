import pytest
from fastapi import HTTPException

from backend.services.tts_service import TTSService
from backend.speech.voice_language_capabilities import stt_languages


def test_every_stt_language_has_a_tts_route():
    assert stt_languages() <= set(TTSService.LANGUAGE_CODES)


def test_tts_routes_are_provider_explicit():
    assert TTSService.LANGUAGE_CODES["english"] == "gtts:en"
    assert TTSService.LANGUAGE_CODES["hindi"] == "gtts:hi"
    for language in stt_languages() - {"english", "hindi"}:
        assert TTSService.LANGUAGE_CODES[language].startswith("parler:")


@pytest.mark.asyncio
async def test_parler_route_returns_existing_response_contract(tmp_path, monkeypatch):
    service = TTSService()
    service.AUDIO_DIR = tmp_path

    def fake_generate(text, language, output_path):
        output_path.write_bytes(b"RIFF-test-wav")

    monkeypatch.setattr(service, "_generate_parler_wav", fake_generate)

    from backend.schemas.tts import TTSRequest
    result = await service.generate_audio(TTSRequest(text="नमस्ते", language="bengali"))

    data = result.get("data", result)
    assert data["language"] == "bengali"
    assert data["format"] == "wav"
    assert data["provider"] == "AI4Bharat Indic Parler-TTS"
    assert (tmp_path / data["filename"]).is_file()


@pytest.mark.asyncio
async def test_empty_text_is_rejected():
    from backend.schemas.tts import TTSRequest
    service = TTSService()
    with pytest.raises(HTTPException) as exc:
        await service.generate_audio(TTSRequest(text="  ", language="hindi"))
    assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_unsupported_language_is_rejected():
    from backend.schemas.tts import TTSRequest
    service = TTSService()
    with pytest.raises(HTTPException) as exc:
        await service.generate_audio(TTSRequest(text="hello", language="tai_khamti"))
    assert exc.value.status_code == 400
