import asyncio
from types import SimpleNamespace
import pytest
from langchain_core.messages import AIMessage, HumanMessage
from backend.llm.client_factory import ResilientLLM, TaskAwareLLM

class FakeProvider:
    def __init__(self, text=None, error=None, chunks=None):
        self.text=text; self.error=error; self.chunks=chunks or []
        self.invoke_calls=0; self.stream_calls=0
    async def ainvoke(self,messages):
        self.invoke_calls+=1
        if self.error: raise self.error
        return AIMessage(content=self.text or "ok")
    async def astream(self,messages):
        self.stream_calls+=1
        if self.error: raise self.error
        for item in self.chunks: yield AIMessage(content=item)

@pytest.mark.asyncio
async def test_invoke_falls_back_to_gemini_only_for_failed_request():
    primary=FakeProvider(error=RuntimeError("429")); gemini=FakeProvider("gemini answer")
    router=ResilientLLM(primary,gemini)
    result=await router.ainvoke([HumanMessage(content="hello")])
    assert result.content=="gemini answer" and gemini.invoke_calls==1

@pytest.mark.asyncio
async def test_stream_discards_partial_groq_before_gemini_fallback():
    class PartialFailure(FakeProvider):
        async def astream(self,messages):
            yield AIMessage(content="partial groq")
            raise RuntimeError("stream disconnected")
    primary=PartialFailure(); gemini=FakeProvider(chunks=["gemini ","answer"])
    result=[x async for x in ResilientLLM(primary,gemini).astream([HumanMessage(content="hello")])]
    assert "".join(x.content for x in result)=="gemini answer"

@pytest.mark.asyncio
async def test_primary_success_does_not_call_gemini():
    primary=FakeProvider("groq answer"); gemini=FakeProvider("unused")
    result=await ResilientLLM(primary,gemini).ainvoke([HumanMessage(content="hello")])
    assert result.content=="groq answer" and gemini.invoke_calls==0

@pytest.mark.asyncio
async def test_both_providers_fail_returns_sanitized_error():
    router=ResilientLLM(FakeProvider(error=ValueError("primary secret")),FakeProvider(error=TimeoutError("fallback secret")))
    with pytest.raises(RuntimeError) as err:
        await router.ainvoke([HumanMessage(content="hello")])
    assert "ValueError" in str(err.value) and "fallback secret" not in str(err.value)
