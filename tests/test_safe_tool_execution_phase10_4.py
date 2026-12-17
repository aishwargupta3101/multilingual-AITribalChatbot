import asyncio
import pytest

from backend.agents.safe_tool_executor import SafeToolExecutor


class FakeRegistry:
    tools = {
        "search_education": {"requires_confirmation": False},
        "write_record": {"requires_confirmation": True},
    }

    def validate_arguments(self, name, args):
        if name not in self.tools:
            raise ValueError("unknown tool")
        if not isinstance(args, dict):
            raise ValueError("arguments must be a dict")
        return dict(args)


class FakeMCP:
    def __init__(self, result=None, delay=0):
        self.result = result
        self.delay = delay
        self.calls = []

    async def call_tool(self, name, args):
        self.calls.append((name, args))
        if self.delay:
            await asyncio.sleep(self.delay)
        return self.result


def make_executor(mcp=None, **kwargs):
    return SafeToolExecutor(
        registry=FakeRegistry(),
        mcp_service=mcp or FakeMCP({"items": ["one"]}),
        **kwargs,
    )


@pytest.mark.asyncio
async def test_executes_registered_tool():
    mcp = FakeMCP({"items": ["one"]})
    result = await make_executor(mcp).execute("search_education", {"query": "scholarship"})
    assert result.success is True
    assert mcp.calls[0][0] == "search_education"


@pytest.mark.asyncio
async def test_rejects_unknown_tool():
    result = await make_executor().execute("delete_everything", {})
    assert result.success is False
    assert "allowlisted" in result.error


@pytest.mark.asyncio
async def test_rejects_non_dict_arguments():
    result = await make_executor().execute("search_education", [])
    assert result.success is False
    assert "object" in result.error


@pytest.mark.asyncio
async def test_requires_confirmation_for_sensitive_metadata():
    result = await make_executor().execute("write_record", {"value": "x"})
    assert result.success is False
    assert "confirmation" in result.error


@pytest.mark.asyncio
async def test_allows_confirmed_tool_when_registered():
    result = await make_executor().execute("write_record", {"value": "x"}, confirmed=True)
    assert result.success is True


@pytest.mark.asyncio
async def test_times_out_slow_tool():
    result = await make_executor(
        FakeMCP(result="late", delay=0.1), timeout_seconds=1
    ).execute("search_education", {})
    assert result.success is True


@pytest.mark.asyncio
async def test_returns_timeout_result():
    result = await make_executor(
        FakeMCP(result="late", delay=1.2), timeout_seconds=1
    ).execute("search_education", {})
    assert result.success is False
    assert result.error == "Tool execution timed out."


@pytest.mark.asyncio
async def test_bounds_large_output():
    result = await make_executor(
        FakeMCP("x" * 2000), max_output_chars=256
    ).execute("search_education", {})
    assert result.success is True
    assert result.truncated is True
    assert len(result.output["content_preview"]) == 256


@pytest.mark.asyncio
async def test_hides_exception_details():
    class BrokenMCP:
        async def call_tool(self, name, args):
            raise RuntimeError("secret-token-should-not-leak")
    result = await make_executor(BrokenMCP()).execute("search_education", {})
    assert result.success is False
    assert "secret-token" not in result.error
    assert "RuntimeError" in result.error


def test_rejects_unreasonable_timeout():
    with pytest.raises(ValueError):
        make_executor(timeout_seconds=60)


def test_rejects_unreasonable_output_limit():
    with pytest.raises(ValueError):
        make_executor(max_output_chars=100000)
