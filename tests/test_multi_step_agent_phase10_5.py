from types import SimpleNamespace
import pytest

from backend.agents.tool_registry import tool_registry
from backend.agents.multi_step_agent import MultiStepAgent
from backend.agents.safe_tool_executor import SafeToolExecutor


class FakeMCP:
    def __init__(self, fail_on=None):
        self.calls = []
        self.fail_on = fail_on

    async def call_tool(self, name, args):
        self.calls.append(name)
        if name == self.fail_on:
            raise RuntimeError("backend failure")
        return {"tool": name, "query": args.get("query")}


def make_agent(fail_on=None):
    mcp = FakeMCP(fail_on=fail_on)
    executor = SafeToolExecutor(
        registry=tool_registry,
        mcp_service=mcp,
        timeout_seconds=2,
        max_output_chars=1000,
    )
    agent = MultiStepAgent(executor=executor, registry=tool_registry)
    return agent, mcp


def test_builds_two_domain_plan_in_selector_priority_order():
    agent, _ = make_agent()
    plan = agent.create_plan("Find scholarships and jobs for engineering students")
    names = [step.tool_name for step in plan.steps]
    assert names == ["search_education", "search_employment"]
    assert plan.steps[1].depends_on == ["step_1"]


def test_builds_three_domain_plan_within_limit():
    agent, _ = make_agent()
    plan = agent.create_plan(
        "Find scholarships, government schemes and employment opportunities"
    )
    assert len(plan.steps) == 3
    assert plan.steps[2].depends_on == ["step_2"]


def test_single_domain_plan_uses_matching_tool():
    agent, _ = make_agent()
    plan = agent.create_plan("Find scholarship options")
    assert len(plan.steps) == 1
    assert plan.steps[0].tool_name == "search_education"


def test_general_request_falls_back_to_existing_planner():
    agent, _ = make_agent()
    plan = agent.create_plan("Tell me about useful resources")
    assert len(plan.steps) == 1
    assert plan.steps[0].tool_name == "search_all_knowledge"


def test_rejects_empty_goal():
    agent, _ = make_agent()
    with pytest.raises(ValueError):
        agent.create_plan("  ")


def test_rejects_long_goal():
    agent, _ = make_agent()
    with pytest.raises(ValueError):
        agent.create_plan("x" * 2001)


@pytest.mark.asyncio
async def test_runs_steps_sequentially_and_returns_all_results():
    agent, mcp = make_agent()
    plan = agent.create_plan("Find scholarships and jobs")
    result = await agent.run(agent.authorize(plan))
    assert result.success is True
    assert mcp.calls == ["search_education", "search_employment"]
    assert len(result.step_results) == 2


@pytest.mark.asyncio
async def test_stops_after_first_failed_step():
    agent, mcp = make_agent(fail_on="search_education")
    plan = agent.create_plan("Find scholarships and jobs")
    result = await agent.run(agent.authorize(plan))
    assert result.success is False
    assert result.stopped_at == "step_1"
    assert mcp.calls == ["search_education"]


@pytest.mark.asyncio
async def test_requires_executor_for_execution():
    agent = MultiStepAgent(registry=tool_registry)
    plan = agent.create_plan("Find scholarships")
    with pytest.raises(RuntimeError, match="safe tool executor"):
        await agent.run(plan)


@pytest.mark.asyncio
async def test_rejects_invalid_plan_size():
    agent, _ = make_agent()
    plan = agent.create_plan("Find scholarships")
    invalid = SimpleNamespace(goal=plan.goal, steps=[])
    with pytest.raises(TypeError):
        await agent.run(invalid)


@pytest.mark.asyncio
async def test_rejects_unmet_dependencies():
    agent, _ = make_agent()
    plan = agent.create_plan("Find scholarships and jobs")
    from dataclasses import replace
    broken_step = replace(plan.steps[0], depends_on=["missing"])
    broken_plan = replace(plan, steps=[broken_step])
    result = await agent.run(agent.authorize(broken_plan))
    assert result.success is False
    assert "Unmet dependency" in result.error


def test_uses_real_registry_interface():
    # Phase 10.4 executor must discover tools through ToolRegistry.list_tools,
    # not assume a public .tools dictionary.
    agent, _ = make_agent()
    assert agent.registry.get_tool("search_education") is not None
