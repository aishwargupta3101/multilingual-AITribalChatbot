def test_voice_client_posts_audio_and_session(monkeypatch):
    import requests
    from frontend.api import client as module
    captured = {}
    class Response:
        def raise_for_status(self): pass
        def json(self): return {"success": True, "answer": "Hi", "session_id": "s1"}
    def post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return Response()
    monkeypatch.setattr(requests, "post", post)
    result = module.APIClient.voice_conversation(b"audio", "english", "hindi", "s1")
    assert result["success"] is True
    assert captured["url"].endswith("/api/v1/voice/conversation")
    assert captured["data"]["session_id"] == "s1"
    assert captured["data"]["response_language"] == "hindi"


def test_voice_client_rejects_empty_recording():
    from frontend.api.client import APIClient
    result = APIClient.voice_conversation(b"", "english", "english", "s1")
    assert result["success"] is False
    assert result["stage"] == "upload"
