import pytest

from backend.agents.tool_registry import tool_registry
from backend.agents.tool_selector import IntelligentToolSelector


@pytest.mark.parametrize(
    "query,expected",
    [
        ("Find scholarships for college students", "search_education"),
        ("सरकारी योजना और लाभ", "search_government_schemes"),
        ("How can I find a job or career?", "search_employment"),
        ("Nearest hospital and healthcare guidance", "search_daily_life"),
        ("Tell me something useful", "search_all_knowledge"),
    ],
)
def test_selects_expected_existing_tool(query, expected):
    selection = IntelligentToolSelector().select(query)
    assert selection.tool_name == expected
    assert tool_registry.get_tool(selection.tool_name) is not None


def test_selection_exposes_explainable_reason():
    selection = IntelligentToolSelector().select("student scholarship")
    assert selection.category == "education"
    assert selection.matched_terms
    assert "Matched education terms" in selection.reason


def test_existing_priority_is_preserved_for_multiple_domains():
    selection = IntelligentToolSelector().select("student looking for government job")
    assert selection.tool_name == "search_education"


def test_empty_query_is_rejected():
    with pytest.raises(ValueError, match="cannot be empty"):
        IntelligentToolSelector().select("   ")


def test_non_string_query_is_rejected():
    with pytest.raises(TypeError):
        IntelligentToolSelector().select(None)
