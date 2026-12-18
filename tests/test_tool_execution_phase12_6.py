import asyncio
from dataclasses import dataclass
import pytest
from backend.agents.safe_tool_executor import SafeToolExecutor
from backend.agents.tool_execution_manager import ToolExecutionManager

class Registry:
    def __init__(self):
        self._tools = {"lookup": {"requires_confirmation": False}}
    def list_tools(self):
        return list(self._tools)
    def get_tool(self, name):
        return self._tools.get(name)
    def validate_arguments(self, name, args):
        if name not in self._tools: raise ValueError("unknown")
        if set(args) != {"query"} or not isinstance(args["query"], str): raise ValueError("bad args")
        return dict(args)

class MCP:
    def __init__(self): self.calls = []
    async def call_tool(self, name, args):
        self.calls.append((name, args))
        return {"answer": "ok"}

@dataclass
class Task:
    task_id: str
    tool_name: str = "lookup"
    arguments: dict = None
    depends_on: tuple = ()
    def __post_init__(self):
        if self.arguments is None: self.arguments = {"query": "hello"}

@dataclass
class Decomposition:
    tasks: tuple
    execution_order: tuple
    requires_confirmation: bool = False

def test_empty_allowlist_denies_everything():
    mcp = MCP()
    executor = SafeToolExecutor(Registry(), mcp, allowed_tools=set())
    result = asyncio.run(executor.execute("lookup", {"query": "x"}))
    assert not result.success and "allowlisted" in result.error
    assert not mcp.calls

def test_none_allowlist_uses_registered_tools():
    mcp = MCP()
    executor = SafeToolExecutor(Registry(), mcp)
    result = asyncio.run(executor.execute("lookup", {"query": "x"}))
    assert result.success and len(mcp.calls) == 1

def test_invalid_arguments_never_reach_mcp():
    mcp = MCP()
    executor = SafeToolExecutor(Registry(), mcp)
    result = asyncio.run(executor.execute("lookup", {"query": 12}))
    assert not result.success and not mcp.calls

def test_unknown_registered_tool_denied():
    mcp = MCP()
    executor = SafeToolExecutor(Registry(), mcp)
    result = asyncio.run(executor.execute("missing", {"query": "x"}))
    assert not result.success and not mcp.calls

def test_execution_requires_explicit_authorization():
    mcp = MCP()
    manager = ToolExecutionManager(SafeToolExecutor(Registry(), mcp))
    plan = Decomposition((Task("t1"),), ("t1",))
    result = asyncio.run(manager.execute_decomposition(plan))
    assert not result["success"] and not mcp.calls

def test_authorized_decomposition_executes_in_order():
    mcp = MCP()
    manager = ToolExecutionManager(SafeToolExecutor(Registry(), mcp))
    plan = Decomposition((Task("t1"), Task("t2", depends_on=("t1",))), ("t1", "t2"))
    result = asyncio.run(manager.execute_decomposition(plan, authorized=True))
    assert result["success"] and len(mcp.calls) == 2

def test_confirmation_required_before_any_task_runs():
    mcp = MCP()
    manager = ToolExecutionManager(SafeToolExecutor(Registry(), mcp))
    plan = Decomposition((Task("t1"),), ("t1",), True)
    result = asyncio.run(manager.execute_decomposition(plan, authorized=True))
    assert not result["success"] and not mcp.calls

def test_failed_task_stops_following_tasks():
    class BrokenMCP:
        async def call_tool(self, name, args): raise RuntimeError("secret detail")
    manager = ToolExecutionManager(SafeToolExecutor(Registry(), BrokenMCP()))
    plan = Decomposition((Task("t1"), Task("t2", depends_on=("t1",))), ("t1", "t2"))
    result = asyncio.run(manager.execute_decomposition(plan, authorized=True))
    assert not result["success"] and len(result["step_results"]) == 1
