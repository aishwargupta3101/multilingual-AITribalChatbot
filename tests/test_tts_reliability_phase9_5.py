import asyncio
from pathlib import Path

import pytest
from fastapi import HTTPException

from backend.services.tts_service import TTSService


class FakeRequest:
    def __init__(self, text, language="english"):
        self.text = text
        self.language = language


def test_tts_rejects_empty_text():
    service = TTSService()
    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.generate_audio(FakeRequest("   ")))
    assert exc.value.status_code == 400


def test_tts_rejects_unsupported_language():
    service = TTSService()
    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.generate_audio(FakeRequest("Hello", "tai_khamti")))
    assert exc.value.status_code == 400


def test_tts_enforces_configured_text_limit(monkeypatch):
    monkeypatch.setenv("TTS_MAX_TEXT_CHARS", "3")
    service = TTSService()
    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.generate_audio(FakeRequest("Hello")))
    assert exc.value.status_code == 413


def test_tts_invalid_limit_uses_safe_default(monkeypatch):
    monkeypatch.setenv("TTS_MAX_TEXT_CHARS", "not-a-number")
    assert TTSService.max_text_chars() == TTSService.DEFAULT_MAX_TEXT_CHARS


def test_tts_rejects_zero_length_provider_output(monkeypatch, tmp_path):
    service = TTSService()
    service.AUDIO_DIR = tmp_path

    def empty_file(text, language_code, audio_path):
        Path(audio_path).write_bytes(b"")

    monkeypatch.setattr(service, "_generate_file", empty_file)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.generate_audio(FakeRequest("Hello")))

    assert exc.value.status_code == 502
    assert list(tmp_path.iterdir()) == []


def test_tts_provider_failure_cleans_partial_output(monkeypatch, tmp_path):
    service = TTSService()
    service.AUDIO_DIR = tmp_path

    def partial_then_fail(text, language_code, audio_path):
        Path(audio_path).write_bytes(b"partial")
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(service, "_generate_file", partial_then_fail)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.generate_audio(FakeRequest("Hello")))

    assert exc.value.status_code == 502
    assert list(tmp_path.iterdir()) == []
