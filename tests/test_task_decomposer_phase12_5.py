from dataclasses import replace
import pytest
from backend.agents.agent_planner import AgentPlan, AgentPlanStep
from backend.agents.multi_step_agent import MultiStepAgent
from backend.agents.task_decomposer import TaskDecomposer
from backend.agents.tool_registry import tool_registry
def make_decomposer():
    return TaskDecomposer(agent=MultiStepAgent(registry=tool_registry))
def test_decomposes_two_domain_goal_in_dependency_order():
    result = make_decomposer().decompose("Find scholarships and jobs for engineering students")
    assert len(result.tasks) == 2
    assert result.tasks[0].tool_name == "search_education"
    assert result.tasks[1].tool_name == "search_employment"
    assert result.tasks[1].depends_on == ("step_1",)
    assert result.execution_order == ("step_1", "step_2")
def test_decomposition_never_enables_execution():
    result = make_decomposer().decompose("Find scholarships")
    assert result.execution_enabled is False
    assert result.to_dict()["execution_enabled"] is False
def test_general_goal_uses_existing_planner():
    result = make_decomposer().decompose("Tell me about useful resources")
    assert len(result.tasks) == 1
    assert result.tasks[0].tool_name == "search_all_knowledge"
@pytest.mark.parametrize("goal", ["", "  ", None, 42, "x" * 2001])
def test_rejects_invalid_goal(goal):
    with pytest.raises(ValueError):
        make_decomposer().decompose(goal)
def test_rejects_duplicate_task_ids():
    d = make_decomposer()
    step = AgentPlanStep("same", "search_education", "education", {"query": "x", "limit": 10})
    plan = AgentPlan("x", "education", "test", [step, step])
    with pytest.raises(ValueError, match="unique"):
        d.from_plan(plan)
def test_rejects_unknown_dependency():
    d = make_decomposer()
    step = AgentPlanStep("step_1", "search_education", "education", {"query": "x"}, ["missing"])
    with pytest.raises(ValueError, match="unknown dependencies"):
        d.from_plan(AgentPlan("x", "education", "test", [step]))
def test_rejects_forward_dependency_or_cycle():
    d = make_decomposer()
    first = AgentPlanStep("step_1", "search_education", "education", {"query": "x"}, ["step_2"])
    second = AgentPlanStep("step_2", "search_employment", "employment", {"query": "x"})
    with pytest.raises(ValueError, match="dependency order/cycle"):
        d.from_plan(AgentPlan("x", "multi_domain", "test", [first, second]))
def test_rejects_more_than_three_tasks():
    d = make_decomposer()
    steps = [AgentPlanStep(f"step_{i}", "search_education", "education", {"query": "x"}, [f"step_{i-1}"] if i > 1 else []) for i in range(1, 5)]
    with pytest.raises(ValueError, match="between 1 and 3"):
        d.from_plan(AgentPlan("x", "education", "test", steps))
