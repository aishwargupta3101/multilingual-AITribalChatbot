import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.datastructures import UploadFile

from backend.speech import speech_router
from backend.speech.whisper_service import WhisperService


def make_upload(name, content):
    from io import BytesIO
    return UploadFile(filename=name, file=BytesIO(content))


def test_save_temp_audio_streams_supported_format_and_cleanup():
    path = asyncio.run(
        speech_router.save_temp_audio(make_upload("recording.wav", b"audio-data"))
    )
    try:
        assert Path(path).suffix == ".wav"
        assert Path(path).read_bytes() == b"audio-data"
    finally:
        speech_router.cleanup_temp_audio(path)
    assert not Path(path).exists()


def test_save_temp_audio_rejects_unsupported_extension():
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            speech_router.save_temp_audio(make_upload("recording.exe", b"audio-data"))
        )
    assert exc.value.status_code == 415


def test_save_temp_audio_rejects_empty_file():
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            speech_router.save_temp_audio(make_upload("recording.wav", b""))
        )
    assert exc.value.status_code == 400


def test_save_temp_audio_enforces_size_limit(monkeypatch):
    monkeypatch.setattr(speech_router, "MAX_AUDIO_UPLOAD_BYTES", 4)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            speech_router.save_temp_audio(make_upload("recording.wav", b"12345"))
        )
    assert exc.value.status_code == 413


def test_whisper_model_is_loaded_only_once_under_concurrent_calls(monkeypatch):
    calls = []

    class FakeModel:
        def __init__(self, **kwargs):
            calls.append(kwargs)

    monkeypatch.setattr("backend.speech.whisper_service.WhisperModel", FakeModel)
    service = WhisperService()

    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        models = list(pool.map(lambda _: service.load_model(), range(16)))

    assert len(calls) == 1
    assert all(model is models[0] for model in models)


def test_whisper_transcribe_preserves_result_contract(monkeypatch):
    class FakeModel:
        def transcribe(self, path, **kwargs):
            assert path == "sample.wav"
            assert kwargs["language"] == "en"
            return (
                [SimpleNamespace(text=" Hello "), SimpleNamespace(text="world ")],
                SimpleNamespace(language="en", language_probability=0.98),
            )

    service = WhisperService()
    service.model = FakeModel()
    result = service.transcribe("sample.wav", language="en")

    assert result == {
        "text": "Hello world",
        "language": "en",
        "language_probability": 0.98,
    }
