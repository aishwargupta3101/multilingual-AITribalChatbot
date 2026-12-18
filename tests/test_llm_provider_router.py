import asyncio
import pytest
from langchain_core.messages import AIMessage, HumanMessage
from backend.llm.client_factory import (
    ResilientLLM, TaskAwareLLM, TaskModelSelector
)


class FakeProvider:
    def __init__(self, result=None, error=None, stream_chunks=None, stream_error=None, model=None):
        self.result = result
        self.error = error
        self.stream_chunks = stream_chunks or []
        self.stream_error = stream_error
        self.invoke_calls = 0
        self.stream_calls = 0
        self.model = model

    async def ainvoke(self, messages):
        self.invoke_calls += 1
        if self.error:
            raise self.error
        return self.result

    async def astream(self, messages):
        self.stream_calls += 1
        for chunk in self.stream_chunks:
            if isinstance(chunk, Exception):
                raise chunk
            yield chunk
        if self.stream_error:
            raise self.stream_error


def test_primary_success_does_not_call_fallback():
    async def run():
        primary = FakeProvider(result=AIMessage(content="primary"))
        fallback = FakeProvider(result=AIMessage(content="fallback"))
        result = await ResilientLLM(primary, fallback).ainvoke([])
        assert result.content == "primary"
        assert primary.invoke_calls == 1 and fallback.invoke_calls == 0
    asyncio.run(run())


def test_primary_failure_uses_fallback_for_that_request():
    async def run():
        primary = FakeProvider(error=RuntimeError("temporary outage"))
        fallback = FakeProvider(result=AIMessage(content="fallback"))
        result = await ResilientLLM(primary, fallback).ainvoke([])
        assert result.content == "fallback" and fallback.invoke_calls == 1
    asyncio.run(run())


def test_primary_is_retried_on_next_request_after_fallback():
    async def run():
        primary = FakeProvider(result=AIMessage(content="recovered"))
        fallback = FakeProvider(result=AIMessage(content="fallback"))
        router = ResilientLLM(primary, fallback)
        assert (await router.ainvoke([])).content == "recovered"
        assert (await router.ainvoke([])).content == "recovered"
        assert primary.invoke_calls == 2 and fallback.invoke_calls == 0
    asyncio.run(run())


def test_stream_fallback_does_not_mix_partial_primary_output():
    async def run():
        primary = FakeProvider(stream_chunks=[AIMessage(content="partial"), RuntimeError("failed")])
        fallback = FakeProvider(stream_chunks=[AIMessage(content="fallback "), AIMessage(content="answer")])
        output = [chunk.content async for chunk in ResilientLLM(primary, fallback).astream([])]
        assert "".join(output) == "fallback answer"
    asyncio.run(run())


def test_empty_primary_response_uses_fallback():
    async def run():
        primary = FakeProvider(result=AIMessage(content="  "))
        fallback = FakeProvider(result=AIMessage(content="usable"))
        assert (await ResilientLLM(primary, fallback).ainvoke([])).content == "usable"
    asyncio.run(run())


def test_both_providers_failing_returns_clear_error():
    async def run():
        router = ResilientLLM(
            FakeProvider(error=TimeoutError("primary timeout")),
            FakeProvider(error=ConnectionError("fallback offline")),
        )
        with pytest.raises(RuntimeError, match="All configured LLM providers failed"):
            await router.ainvoke([])
    asyncio.run(run())


@pytest.mark.parametrize(("prompt", "expected"), [
    ("Please debug this Python traceback", "coding"),
    ("Write code for a REST API", "coding"),
    ("Research recent evidence and citations", "research"),
    ("Derive this equation step by step", "reasoning"),
    ("hello", "simple"),
    ("Plan a product launch", "general"),
])
def test_task_selector_profiles(prompt, expected):
    assert TaskModelSelector().select([HumanMessage(content=prompt)]) == expected


def test_task_router_uses_configured_task_model_and_caches_client(monkeypatch):
    async def run():
        monkeypatch.setenv("GROQ_MODEL_CODING", "coding-model")
        default = FakeProvider(result=AIMessage(content="default"), model="default-model")
        fallback = FakeProvider(result=AIMessage(content="fallback"))
        built = []
        def builder(provider, model):
            client = FakeProvider(result=AIMessage(content=model), model=model)
            built.append((provider, model, client))
            return client
        router = TaskAwareLLM(
            ResilientLLM(default, fallback), "groq", "default-model",
            fallback=fallback, provider_builder=builder
        )
        prompt = [HumanMessage(content="Debug this Python traceback")]
        assert (await router.ainvoke(prompt)).content == "coding-model"
        assert (await router.ainvoke(prompt)).content == "coding-model"
        assert len(built) == 1
        assert built[0][0:2] == ("groq", "coding-model")
        assert default.invoke_calls == 0
    asyncio.run(run())


def test_task_router_uses_default_when_profile_is_not_configured(monkeypatch):
    async def run():
        monkeypatch.delenv("GROQ_MODEL_RESEARCH", raising=False)
        default = FakeProvider(result=AIMessage(content="default"), model="default-model")
        router = TaskAwareLLM(default, "groq", "default-model")
        result = await router.ainvoke([HumanMessage(content="Research this topic")])
        assert result.content == "default"
        assert default.invoke_calls == 1
    asyncio.run(run())


def test_task_model_clients_are_isolated_between_profiles(monkeypatch):
    async def run():
        monkeypatch.setenv("GROQ_MODEL_CODING", "model-a")
        monkeypatch.setenv("GROQ_MODEL_RESEARCH", "model-b")
        made = []
        def builder(provider, model):
            client = FakeProvider(result=AIMessage(content=model), model=model)
            made.append(client)
            return client
        default = FakeProvider(result=AIMessage(content="default"), model="base")
        router = TaskAwareLLM(default, "groq", "base", provider_builder=builder)
        a = await router.ainvoke([HumanMessage(content="Debug this code")])
        b = await router.ainvoke([HumanMessage(content="Research with citations")])
        assert a.content == "model-a" and b.content == "model-b"
        assert len(made) == 2 and made[0] is not made[1]
    asyncio.run(run())

def test_task_selector_ignores_system_prompt_keywords():
    from langchain_core.messages import SystemMessage
    messages = [
        SystemMessage(content="For coding, research, and reasoning tasks use specialist models."),
        HumanMessage(content="Can you suggest a name for my project?"),
    ]
    assert TaskModelSelector().select(messages) == "general"
