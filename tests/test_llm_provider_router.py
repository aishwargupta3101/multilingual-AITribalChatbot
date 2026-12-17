import asyncio
import pytest
from langchain_core.messages import AIMessage
from backend.llm.client_factory import ResilientLLM

class FakeProvider:
    def __init__(self, result=None, error=None, stream_chunks=None, stream_error=None):
        self.result = result
        self.error = error
        self.stream_chunks = stream_chunks or []
        self.stream_error = stream_error
        self.invoke_calls = 0
        self.stream_calls = 0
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
        router = ResilientLLM(primary, fallback)
        result = await router.ainvoke([])
        assert result.content == "primary"
        assert primary.invoke_calls == 1
        assert fallback.invoke_calls == 0
    asyncio.run(run())

def test_primary_failure_uses_fallback_for_that_request():
    async def run():
        primary = FakeProvider(error=RuntimeError("temporary outage"))
        fallback = FakeProvider(result=AIMessage(content="fallback"))
        router = ResilientLLM(primary, fallback)
        result = await router.ainvoke([])
        assert result.content == "fallback"
        assert fallback.invoke_calls == 1
    asyncio.run(run())

def test_primary_is_retried_on_next_request_after_fallback():
    async def run():
        primary = FakeProvider(result=AIMessage(content="recovered"))
        fallback = FakeProvider(result=AIMessage(content="fallback"))
        router = ResilientLLM(primary, fallback)
        first = await router.ainvoke([])
        second = await router.ainvoke([])
        assert first.content == "recovered"
        assert second.content == "recovered"
        assert primary.invoke_calls == 2
        assert fallback.invoke_calls == 0
    asyncio.run(run())

def test_stream_fallback_does_not_mix_partial_primary_output():
    async def run():
        primary = FakeProvider(
            stream_chunks=[AIMessage(content="partial"), RuntimeError("stream failed")]
        )
        fallback = FakeProvider(
            stream_chunks=[AIMessage(content="fallback "), AIMessage(content="answer")]
        )
        router = ResilientLLM(primary, fallback)
        output = [chunk.content async for chunk in router.astream([])]
        assert "".join(output) == "fallback answer"
    asyncio.run(run())

def test_empty_primary_response_uses_fallback():
    async def run():
        primary = FakeProvider(result=AIMessage(content="  "))
        fallback = FakeProvider(result=AIMessage(content="usable"))
        router = ResilientLLM(primary, fallback)
        result = await router.ainvoke([])
        assert result.content == "usable"
    asyncio.run(run())

def test_both_providers_failing_returns_clear_error():
    async def run():
        primary = FakeProvider(error=TimeoutError("primary timeout"))
        fallback = FakeProvider(error=ConnectionError("fallback offline"))
        router = ResilientLLM(primary, fallback)

        with pytest.raises(RuntimeError, match="All configured LLM providers failed"):
            await router.ainvoke([])

    asyncio.run(run())
