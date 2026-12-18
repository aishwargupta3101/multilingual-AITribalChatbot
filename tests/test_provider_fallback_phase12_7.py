import asyncio
from types import SimpleNamespace
from langchain_core.messages import AIMessage
import backend.llm.client_factory as factory

class Provider:
    def __init__(self, result=None, error=None, model="default"):
        self.result, self.error, self.model = result, error, model
        self.calls = 0
    async def ainvoke(self, messages):
        self.calls += 1
        if self.error:
            raise self.error
        return self.result
    async def astream(self, messages):
        if self.error:
            raise self.error
        yield self.result

def test_optional_fallback_initialization_failure_keeps_primary(monkeypatch):
    primary = Provider(AIMessage(content="primary"), model="main")
    def build(name, model=None):
        if name == "groq":
            return primary
        raise RuntimeError("Ollama unavailable")
    monkeypatch.setattr(factory, "_build_provider", build)
    monkeypatch.setattr(factory, "settings", SimpleNamespace(
        LLM_PROVIDER="groq", LLM_FALLBACK_TO_OLLAMA=True
    ))
    llm = factory.create_llm()
    assert isinstance(llm, factory.TaskAwareLLM)
    assert llm.fallback is None
    assert asyncio.run(llm.ainvoke([SimpleNamespace(type="human", content="hello")])).content == "primary"

def test_task_profile_client_init_failure_uses_fallback(monkeypatch):
    fallback = Provider(AIMessage(content="fallback"), model="ollama")
    def build(name, model=None):
        raise RuntimeError("profile model unavailable")
    monkeypatch.setattr(factory.os, "getenv", lambda key, default="": "missing-profile-model")
    router = factory.TaskAwareLLM(
        default_router=Provider(AIMessage(content="default")),
        provider_name="groq", default_model="default", fallback=fallback,
        selector=SimpleNamespace(select=lambda messages: "coding"),
        provider_builder=build,
    )
    result = asyncio.run(router.ainvoke([SimpleNamespace(type="human", content="implement code")]))
    assert result.content == "fallback"
    assert fallback.calls == 1

def test_no_fallback_preserves_primary_exception():
    primary = Provider(error=TimeoutError("timeout"))
    router = factory.ResilientLLM(primary, None)
    try:
        asyncio.run(router.ainvoke([]))
    except TimeoutError:
        pass
    else:
        raise AssertionError("Expected primary error when fallback is disabled")

def test_fallback_failure_reports_both_provider_types():
    router = factory.ResilientLLM(
        Provider(error=TimeoutError("primary secret")),
        Provider(error=ConnectionError("fallback secret")),
    )
    try:
        asyncio.run(router.ainvoke([]))
    except RuntimeError as exc:
        assert "All configured LLM providers failed" in str(exc)
        assert "TimeoutError" in str(exc) and "ConnectionError" in str(exc)
        assert "secret" not in str(exc)
    else:
        raise AssertionError("Expected combined provider failure")
