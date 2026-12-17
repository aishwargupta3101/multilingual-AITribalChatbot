from types import SimpleNamespace
import pytest

from backend.agents.agent_planner import AgentPlanner


class FakeSelector:
    def __init__(self, tool="search_education", category="education", reason="education keywords"):
        self.tool = tool
        self.category = category
        self.reason = reason

    def select(self, query):
        return SimpleNamespace(tool_name=self.tool, category=self.category, reason=self.reason)


class FakeRegistry:
    tools = {"search_education": object(), "search_all_knowledge": object()}

    def validate_arguments(self, tool_name, arguments):
        if tool_name not in self.tools:
            raise ValueError("unknown tool")
        assert set(arguments) == {"query", "limit"}
        return dict(arguments)


def planner(selector=None):
    return AgentPlanner(selector=selector or FakeSelector(), registry=FakeRegistry())


def test_creates_one_step_education_plan():
    result = planner().create_plan("Find scholarships for engineering students")
    assert len(result.steps) == 1
    assert result.steps[0].tool_name == "search_education"
    assert result.steps[0].arguments["limit"] == 10


def test_plan_is_not_executed():
    result = planner().create_plan("Find scholarships")
    assert result.execution_enabled is False
    assert result.requires_confirmation is False


def test_plan_serializes_for_audit():
    data = planner().create_plan("Find scholarships").to_dict()
    assert data["steps"][0]["step_id"] == "step_1"
    assert data["execution_enabled"] is False


@pytest.mark.parametrize("goal", ["", "   ", None, 123])
def test_rejects_empty_or_non_string_goal(goal):
    with pytest.raises(ValueError):
        planner().create_plan(goal)


def test_rejects_oversized_goal():
    with pytest.raises(ValueError):
        planner().create_plan("x" * 2001)


def test_rejects_unregistered_tool():
    bad_selector = FakeSelector(tool="delete_database", category="unknown")
    with pytest.raises(ValueError, match="not registered"):
        planner(bad_selector).create_plan("Do something")


def test_keeps_selector_rationale():
    result = planner().create_plan("Find scholarships")
    assert result.rationale == "education keywords"


def test_plan_preserves_original_goal():
    result = planner().create_plan("  Find scholarships  ")
    assert result.goal == "Find scholarships"
