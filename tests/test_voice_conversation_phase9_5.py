import asyncio
import pytest
from fastapi import HTTPException
from backend.speech import voice_conversation_service as module


def test_voice_turn_runs_pipeline_and_preserves_session(monkeypatch):
    calls = {}
    async def stt(audio_path, language):
        return {"success": True, "text": "नमस्ते", "language": "hi", "confidence": .9}
    def translate(text, source_language, target_language):
        calls["translation"] = (text, source_language, target_language)
        return "Hello"
    async def chat(request):
        calls["request"] = request
        return {"success": True, "data": {"answer": "Hello, how can I help?"}}
    monkeypatch.setattr(module.speech_service, "speech_to_text", stt)
    monkeypatch.setattr(module.translation_service, "translate", translate)
    monkeypatch.setattr(module.chat_service, "process_chat", chat)
    monkeypatch.setattr(module, "stt_languages", lambda: {"hindi", "english"})
    monkeypatch.setattr(module, "SUPPORTED_RESPONSE_LANGUAGES", {"english", "hindi"})
    result = asyncio.run(module.VoiceConversationService().process_audio(
        "audio.wav", "hindi", "english", "stable-session"
    ))
    assert result["success"] is True
    assert result["transcription"] == "नमस्ते"
    assert result["answer"] == "Hello, how can I help?"
    assert calls["request"].session_id == "stable-session"
    assert calls["request"].question == "Hello"


def test_voice_turn_stops_after_stt_failure(monkeypatch):
    async def stt(**kwargs):
        return {"success": False, "error": "No speech detected"}
    async def chat(request):
        raise AssertionError("Chat must not run")
    monkeypatch.setattr(module.speech_service, "speech_to_text", stt)
    monkeypatch.setattr(module.chat_service, "process_chat", chat)
    monkeypatch.setattr(module, "stt_languages", lambda: {"english"})
    monkeypatch.setattr(module, "SUPPORTED_RESPONSE_LANGUAGES", {"english"})
    result = asyncio.run(module.VoiceConversationService().process_audio(
        "audio.wav", "english", "english", "s1"
    ))
    assert result["stage"] == "transcription"
    assert result["error"] == "No speech detected"


def test_voice_turn_handles_translation_failure(monkeypatch):
    async def stt(**kwargs):
        return {"success": True, "text": "नमस्ते"}
    def translate(**kwargs):
        raise RuntimeError("translation unavailable")
    monkeypatch.setattr(module.speech_service, "speech_to_text", stt)
    monkeypatch.setattr(module.translation_service, "translate", translate)
    monkeypatch.setattr(module, "stt_languages", lambda: {"hindi"})
    monkeypatch.setattr(module, "SUPPORTED_RESPONSE_LANGUAGES", {"english"})
    result = asyncio.run(module.VoiceConversationService().process_audio(
        "audio.wav", "hindi", "english", "s2"
    ))
    assert result["stage"] == "translation"
    assert result["transcription"] == "नमस्ते"


def test_voice_turn_rejects_unconfigured_stt_language(monkeypatch):
    monkeypatch.setattr(module, "stt_languages", lambda: {"english"})
    monkeypatch.setattr(module, "SUPPORTED_RESPONSE_LANGUAGES", {"english"})
    result = asyncio.run(module.VoiceConversationService().process_audio(
        "audio.wav", "tai_khamti", "english", "s3"
    ))
    assert result["stage"] == "validation"


def test_voice_upload_streams_and_enforces_size(monkeypatch):
    import io
    from backend.speech import voice_capability_router as router_module
    class FakeUpload:
        filename = "sample.wav"
        def __init__(self, data):
            self.stream = io.BytesIO(data)
            self.closed = False
        async def read(self, size=-1):
            return self.stream.read(size)
        async def close(self):
            self.closed = True
    monkeypatch.setattr(router_module, "MAX_VOICE_UPLOAD_BYTES", 5)
    upload = FakeUpload(b"123456")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(router_module._save_voice_upload(upload))
    assert exc.value.status_code == 413
    assert upload.closed is True
