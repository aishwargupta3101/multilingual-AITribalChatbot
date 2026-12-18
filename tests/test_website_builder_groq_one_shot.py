"""Regression tests for the one-request Groq standalone generation policy."""
import pytest

from backend.project_builder import standalone_html_generator as standalone
from backend.project_builder.generator_router import _should_attempt_ai_repair


class _Response:
    def json(self):
        return {
            "choices": [{
                "message": {"content": "<!doctype html><html><head><style>body{}</style></head><body>"},
                "finish_reason": "length",
            }]
        }


@pytest.mark.asyncio
async def test_incomplete_first_response_does_not_trigger_continuation(monkeypatch):
    calls = 0

    async def fake_post(*args, **kwargs):
        nonlocal calls
        calls += 1
        return _Response()

    monkeypatch.setattr(standalone, "_post_groq_chat_completion", fake_post)
    monkeypatch.setattr(standalone, "GROQ_WEBSITE_MAX_CONTINUATIONS", 0)

    with pytest.raises(standalone.StandaloneHTMLGenerationError, match="No continuation request was made"):
        await standalone._generate_html_with_continuations(
            client=object(),
            headers={},
            initial_payload={},
            blueprint={"project_name": "Test"},
            required_routes=[],
        )

    assert calls == 1


def test_groq_standalone_skips_ai_repair():
    assert _should_attempt_ai_repair({"provider": "groq_standalone"}) is False
    assert _should_attempt_ai_repair({"provider": "groq"}) is False
    assert _should_attempt_ai_repair({"provider": "standalone_html"}) is False


@pytest.mark.parametrize("provider", ["v0", "qwen3", ""])
def test_other_providers_keep_existing_repair_path(provider):
    assert _should_attempt_ai_repair({"provider": provider}) is True
