import importlib.util
from pathlib import Path

import httpx
import pytest

# tests/ is one level below the repository root.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = (
    PROJECT_ROOT
    / "backend"
    / "project_builder"
    / "standalone_html_generator.py"
)

if not MODULE_PATH.is_file():
    raise FileNotFoundError(
        f"Could not find standalone_html_generator.py at: {MODULE_PATH}"
    )

spec = importlib.util.spec_from_file_location("standalone_under_test", MODULE_PATH)
if spec is None or spec.loader is None:
    raise ImportError(f"Could not load module from: {MODULE_PATH}")

mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_reset_wait_is_not_capped_at_45_seconds():
    response = httpx.Response(
        429,
        headers={"x-ratelimit-reset-tokens": "91.5s"},
        json={"error": {"message": "rate limit"}},
    )
    assert mod._retry_after_seconds(response, 0) == pytest.approx(92.0)


def test_reset_wait_uses_longest_provider_window():
    response = httpx.Response(
        429,
        headers={
            "retry-after": "4s",
            "x-ratelimit-reset-tokens": "12s",
            "x-ratelimit-reset-requests": "8s",
        },
        json={"error": {"message": "rate limit"}},
    )
    assert mod._retry_after_seconds(response, 0) == pytest.approx(12.5)


@pytest.mark.asyncio
async def test_long_reset_fails_without_early_retry(monkeypatch):
    monkeypatch.setenv("GROQ_RATE_LIMIT_MAX_WAIT_SECONDS", "10")

    class FakeClient:
        calls = 0

        async def post(self, *args, **kwargs):
            self.calls += 1
            return httpx.Response(
                429,
                headers={"x-ratelimit-reset-tokens": "90s"},
                json={"error": {"message": "rate limit"}},
                request=httpx.Request("POST", "https://api.groq.com/test"),
            )

    client = FakeClient()
    with pytest.raises(mod.GroqRateLimitError) as caught:
        await mod._post_groq_chat_completion(
            client, {}, {}, stage="test continuation"
        )

    assert client.calls == 1
    assert caught.value.retry_after_seconds == pytest.approx(90.5)


@pytest.mark.asyncio
async def test_partial_html_is_attached_when_continuation_is_rate_limited(monkeypatch):
    monkeypatch.setenv("GROQ_RATE_LIMIT_MAX_WAIT_SECONDS", "10")
    partial = (
        "<!doctype html><html><head><style>body{color:#111}</style>"
        "</head><body><h1>Draft"
    )

    class FakeClient:
        calls = 0

        async def post(self, *args, **kwargs):
            self.calls += 1
            request = httpx.Request("POST", "https://api.groq.com/test")
            if self.calls == 1:
                return httpx.Response(
                    200,
                    request=request,
                    json={
                        "choices": [
                            {
                                "message": {"content": partial},
                                "finish_reason": "length",
                            }
                        ],
                        "usage": {
                            "prompt_tokens": 100,
                            "completion_tokens": 100,
                            "total_tokens": 200,
                        },
                    },
                )
            return httpx.Response(
                429,
                request=request,
                headers={"x-ratelimit-reset-tokens": "90s"},
                json={"error": {"message": "rate limit"}},
            )

    client = FakeClient()
    with pytest.raises(mod.GroqRateLimitError) as caught:
        await mod._generate_html_with_continuations(
            client, {}, {"model": "test"}, {"project_name": "Test"}, []
        )

    assert caught.value.partial_html == partial
    assert caught.value.stage == "HTML continuation 1"
    assert client.calls == 2
