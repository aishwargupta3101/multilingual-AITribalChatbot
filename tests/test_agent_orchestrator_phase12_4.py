from types import SimpleNamespace
import pytest

from backend.agents.agent_orchestrator import AgentOrchestrator
from backend.agents.multi_step_agent import MultiStepAgent
from backend.agents.safe_tool_executor import SafeToolExecutor
from backend.agents.tool_registry import tool_registry


class FakeMCP:
    def __init__(self): self.calls = []
    async def call_tool(self, name, args):
        self.calls.append(name)
        return {"tool": name, "query": args.get("query")}


def make_orchestrator():
    mcp = FakeMCP()
    executor = SafeToolExecutor(tool_registry, mcp, allowed_tools={"search_education", "search_employment"})
    agent = MultiStepAgent(executor=executor, registry=tool_registry)
    return AgentOrchestrator(agent), mcp


def test_simple_request_keeps_existing_chat_path():
    orchestrator, _ = make_orchestrator()
    decision = orchestrator.decide("Explain recursion", SimpleNamespace(task_kind="coding", knowledge_domain=""))
    assert decision.strategy == "specialist_route"
    assert decision.specialist == "coding_specialist"


def test_multi_domain_knowledge_request_is_coordinated():
    orchestrator, _ = make_orchestrator()
    decision = orchestrator.decide(
        "Find scholarships and jobs for students",
        SimpleNamespace(task_kind="general", knowledge_domain="education"),
    )
    assert decision.strategy == "multi_domain_knowledge"
    assert decision.should_execute_knowledge_tools is True


@pytest.mark.asyncio
async def test_execution_is_blocked_without_explicit_authorization():
    orchestrator, mcp = make_orchestrator()
    result = await orchestrator.execute_knowledge_plan("Find scholarships", authorized=False)
    assert result["blocked"] is True
    assert mcp.calls == []


@pytest.mark.asyncio
async def test_authorized_execution_runs_only_allowlisted_tools():
    orchestrator, mcp = make_orchestrator()
    result = await orchestrator.execute_knowledge_plan(
        "Find scholarships and jobs", authorized=True
    )
    assert result["success"] is True
    assert mcp.calls == ["search_education", "search_employment"]


def test_empty_allowlist_does_not_expand_to_all_registered_tools():
    mcp = FakeMCP()
    executor = SafeToolExecutor(tool_registry, mcp, allowed_tools=set())
    assert executor.allowed_tools == set()


@pytest.mark.asyncio
async def test_plan_cannot_run_until_authorized():
    orchestrator, _ = make_orchestrator()
    plan = orchestrator.multi_step_agent.create_plan("Find scholarships")
    with pytest.raises(PermissionError, match="authorize"):
        await orchestrator.multi_step_agent.run(plan)
