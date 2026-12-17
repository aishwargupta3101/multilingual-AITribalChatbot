import asyncio
from types import SimpleNamespace

from backend.services import web_search_mcp_service as module


def _patch_settings(monkeypatch, **overrides):
    values = {
        "WEB_SEARCH_ENABLED": True,
        "BRAVE_SEARCH_API_KEY": "test-key",
        "WEB_SEARCH_MAX_RESULTS": 5,
        "WEB_SEARCH_MAX_CONTEXT_CHARS": 6000,
        "WEB_SEARCH_TIMEOUT_SECONDS": 30.0,
        "WEB_SEARCH_RETRIES": 1,
        "WEB_SEARCH_RETRY_DELAY_SECONDS": 0.5,
    }
    values.update(overrides)
    monkeypatch.setattr(module, "settings", SimpleNamespace(**values))


def test_collect_results_rejects_invalid_urls_and_deduplicates():
    items = module._collect_result_items({"results": [
        {"title": "A", "url": "https://example.com/a", "description": "one"},
        {"title": "A duplicate", "url": "https://example.com/a"},
        {"title": "Bad", "url": "javascript:alert(1)"},
        {"title": "Relative", "url": "/relative"},
    ]})
    assert len(items) == 1
    assert items[0]["title"] == "A"


def test_search_returns_empty_when_disabled(monkeypatch):
    _patch_settings(monkeypatch, WEB_SEARCH_ENABLED=False)
    service = module.WebSearchMCPService()
    service.enabled = False
    assert asyncio.run(service.search("latest AI news")) == ("", [])


def test_search_retries_then_returns_results(monkeypatch):
    _patch_settings(monkeypatch, WEB_SEARCH_RETRIES=1, WEB_SEARCH_RETRY_DELAY_SECONDS=0)
    service = module.WebSearchMCPService()
    calls = {"count": 0}

    async def fake_search(query, limit):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("temporary MCP failure")
        return "[1] Example\nURL: https://example.com\nSnippet: Result", ["Web: Example — https://example.com"]

    service._search_once = fake_search
    context, sources = asyncio.run(service.search("latest AI news"))
    assert calls["count"] == 2
    assert "Example" in context
    assert len(sources) == 1


def test_search_timeout_retries_and_falls_back(monkeypatch):
    _patch_settings(
        monkeypatch,
        WEB_SEARCH_TIMEOUT_SECONDS=0.01,
        WEB_SEARCH_RETRIES=1,
        WEB_SEARCH_RETRY_DELAY_SECONDS=0,
    )
    service = module.WebSearchMCPService()
    calls = {"count": 0}

    async def slow_search(query, limit):
        calls["count"] += 1
        await asyncio.sleep(0.05)
        return "too late", ["source"]

    service._search_once = slow_search
    assert asyncio.run(service.search("latest AI news")) == ("", [])
    assert calls["count"] == 2


def test_search_rejects_unusable_empty_response(monkeypatch):
    _patch_settings(monkeypatch, WEB_SEARCH_RETRIES=0)
    service = module.WebSearchMCPService()

    async def empty_search(query, limit):
        return "", []

    service._search_once = empty_search
    assert asyncio.run(service.search("latest AI news")) == ("", [])


def test_news_query_rewrite_preserves_original_question():
    query = "latest AI news in India?"
    rewritten = module._prepare_search_query(query)
    assert "latest AI news in India" in rewritten
    assert "individual articles" in rewritten
