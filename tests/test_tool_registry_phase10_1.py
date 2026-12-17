import pytest

from backend.agents.tool_registry import ToolRegistry, tool_registry


def test_registry_contains_only_existing_allowlisted_mcp_tools():
    names = {tool.name for tool in tool_registry.list_tools()}
    assert names == {
        "search_education", "search_government_schemes", "search_daily_life",
        "search_employment", "search_all_knowledge", "list_knowledge_categories",
        "find_official_links",
    }


def test_category_filter_returns_only_matching_tools():
    assert [tool.name for tool in tool_registry.list_tools("education")] == ["search_education"]


def test_valid_search_arguments_are_normalized():
    result = tool_registry.validate_arguments("search_education", {"query": "  scholarships  ", "limit": 5})
    assert result == {"query": "scholarships", "limit": 5}


def test_unknown_tool_is_rejected():
    with pytest.raises(ValueError, match="not registered"):
        tool_registry.validate_arguments("run_shell", {})


def test_unexpected_arguments_are_rejected():
    with pytest.raises(ValueError, match="Unexpected"):
        tool_registry.validate_arguments("search_education", {"query": "school", "command": "whoami"})


def test_missing_query_is_rejected():
    with pytest.raises(ValueError, match="Missing"):
        tool_registry.validate_arguments("search_education", {"limit": 5})


def test_query_type_and_length_are_checked():
    with pytest.raises(TypeError):
        tool_registry.validate_arguments("search_education", {"query": 123})
    with pytest.raises(ValueError):
        tool_registry.validate_arguments("search_education", {"query": " "})
    with pytest.raises(ValueError):
        tool_registry.validate_arguments("search_education", {"query": "x" * 2001})


def test_limit_is_bounded_and_bool_is_not_an_integer():
    with pytest.raises(ValueError):
        tool_registry.validate_arguments("search_education", {"query": "school", "limit": 99})
    with pytest.raises(TypeError):
        tool_registry.validate_arguments("search_education", {"query": "school", "limit": True})


def test_discovery_tool_accepts_no_arguments():
    assert tool_registry.validate_arguments("list_knowledge_categories", {}) == {}


def test_registry_can_be_instantiated_independently():
    registry = ToolRegistry()
    assert registry.get_tool("search_all_knowledge") is not None
    assert registry.get_tool("not_a_tool") is None
