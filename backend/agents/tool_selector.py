"""Deterministic, explainable selection for the existing MCP knowledge tools.

This selector does not execute tools or invoke an LLM. It routes only to names
already present in ToolRegistry and uses a safe general-knowledge fallback.
"""
from __future__ import annotations

from dataclasses import dataclass

from backend.agents.tool_registry import ToolRegistry, tool_registry


@dataclass(frozen=True)
class ToolSelection:
    tool_name: str
    category: str
    matched_terms: tuple[str, ...]
    reason: str


# Keep terms aligned with the existing ChatService routing vocabulary.
_CATEGORY_TERMS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("education", (
        "scholarship", "scholarships", "education", "school", "college",
        "student", "students", "study", "studies", "पढ़ाई", "छात्रवृत्ति",
        "शिक्षा", "स्कूल", "कॉलेज", "छात्र",
    )),
    ("government", (
        "scheme", "schemes", "government", "policy", "policies", "benefit",
        "benefits", "subsidy", "welfare", "government scheme", "योजना",
        "सरकार", "नीति", "लाभ", "सब्सिडी", "कल्याण",
    )),
    ("employment", (
        "job", "jobs", "employment", "career", "careers", "skill", "skills",
        "vacancy", "vacancies", "recruitment", "नौकरी", "रोजगार", "करियर",
        "कौशल", "भर्ती",
    )),
    ("daily_life", (
        "daily life", "health", "travel", "communication", "hospital", "doctor",
        "transport", "healthcare", "स्वास्थ्य", "यात्रा", "संचार", "अस्पताल",
        "डॉक्टर",
    )),
)

_CATEGORY_TO_TOOL = {
    "education": "search_education",
    "government": "search_government_schemes",
    "employment": "search_employment",
    "daily_life": "search_daily_life",
}


class IntelligentToolSelector:
    """Select the best existing knowledge tool with deterministic keyword scoring."""

    def __init__(self, registry: ToolRegistry = tool_registry) -> None:
        self.registry = registry

    def select(self, query: str) -> ToolSelection:
        if not isinstance(query, str):
            raise TypeError("Tool-selection query must be a string.")
        normalized = query.casefold().strip()
        if not normalized:
            raise ValueError("Tool-selection query cannot be empty.")

        # Category order deliberately preserves the previous ChatService priority
        # when a query contains terms from more than one domain.
        for category, terms in _CATEGORY_TERMS:
            matched = tuple(term for term in terms if term.casefold() in normalized)
            if matched:
                tool_name = _CATEGORY_TO_TOOL[category]
                if self.registry.get_tool(tool_name) is None:
                    break
                return ToolSelection(
                    tool_name=tool_name,
                    category=category,
                    matched_terms=matched,
                    reason=f"Matched {category} terms: {', '.join(matched)}",
                )

        fallback = "search_all_knowledge"
        if self.registry.get_tool(fallback) is None:
            raise RuntimeError("The general knowledge fallback is not registered.")
        return ToolSelection(
            tool_name=fallback,
            category="general_knowledge",
            matched_terms=(),
            reason="No specific knowledge domain matched; using general knowledge search.",
        )


intelligent_tool_selector = IntelligentToolSelector()
