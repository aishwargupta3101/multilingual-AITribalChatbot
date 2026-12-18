"""Allowlisted registry for Tribal AI's existing MCP knowledge tools.

This phase only describes and validates tools. It does not execute tools or
change ChatService routing; execution and planning are added in later phases.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    input_schema: Mapping[str, Any]
    category: str
    enabled: bool = True
    requires_confirmation: bool = False


_QUERY_SCHEMA = {
    "type": "object",
    "properties": {"query": {"type": "string", "minLength": 1, "maxLength": 2000}},
    "required": ["query"],
    "additionalProperties": False,
}
_QUERY_LANGUAGE_LIMIT_SCHEMA = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "minLength": 1, "maxLength": 2000},
        "language": {"type": "string", "maxLength": 40},
        "limit": {"type": "integer", "minimum": 1, "maximum": 20},
    },
    "required": ["query"],
    "additionalProperties": False,
}
_LIMIT_SCHEMA = {
    "type": "object",
    "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 20}},
    "additionalProperties": False,
}

_TOOL_DEFINITIONS = (
    ToolDefinition("search_education", "Search education, learning resources and scholarships.", _QUERY_LANGUAGE_LIMIT_SCHEMA, "education"),
    ToolDefinition("search_government_schemes", "Search government schemes, policies and welfare information.", _QUERY_LANGUAGE_LIMIT_SCHEMA, "government"),
    ToolDefinition("search_daily_life", "Search practical daily-life information and guidance.", _QUERY_LANGUAGE_LIMIT_SCHEMA, "daily_life"),
    ToolDefinition("search_employment", "Search employment, career and skill-development information.", _QUERY_LANGUAGE_LIMIT_SCHEMA, "employment"),
    ToolDefinition("search_all_knowledge", "Search across all available knowledge categories.", _QUERY_LANGUAGE_LIMIT_SCHEMA, "general_knowledge"),
    ToolDefinition("list_knowledge_categories", "List available knowledge categories.", {"type": "object", "properties": {}, "additionalProperties": False}, "discovery"),
    ToolDefinition("find_official_links", "Find official resource links stored in the verified knowledge base.", {"type": "object", "properties": {"query": {"type": "string", "minLength": 1, "maxLength": 2000}, "limit": {"type": "integer", "minimum": 1, "maximum": 20}}, "required": ["query"], "additionalProperties": False}, "official_sources"),
)


class ToolRegistry:
    """Read-only allowlist and lightweight input validator for MCP tools."""

    def __init__(self, definitions: tuple[ToolDefinition, ...] = _TOOL_DEFINITIONS):
        self._tools = {item.name: item for item in definitions if item.enabled}

    def list_tools(self, category: str | None = None) -> list[ToolDefinition]:
        tools = self._tools.values()
        if category:
            tools = (tool for tool in tools if tool.category == category)
        return sorted(tools, key=lambda item: item.name)

    def get_tool(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def validate_arguments(self, name: str, arguments: Mapping[str, Any] | None) -> dict[str, Any]:
        tool = self.get_tool(name)
        if tool is None:
            raise ValueError(f"Tool is not registered or enabled: {name}")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, Mapping):
            raise TypeError("Tool arguments must be a mapping.")

        schema = tool.input_schema
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        extra = set(arguments) - set(properties)
        missing = set(required) - set(arguments)
        if extra:
            raise ValueError(f"Unexpected argument(s) for {name}: {', '.join(sorted(extra))}")
        if missing:
            raise ValueError(f"Missing required argument(s) for {name}: {', '.join(sorted(missing))}")

        clean: dict[str, Any] = {}
        for key, value in arguments.items():
            rule = properties[key]
            expected = rule.get("type")
            if expected == "string":
                if not isinstance(value, str):
                    raise TypeError(f"Argument '{key}' must be a string.")
                if rule.get("minLength", 0) and len(value.strip()) < rule["minLength"]:
                    raise ValueError(f"Argument '{key}' cannot be empty.")
                if len(value) > rule.get("maxLength", 10**9):
                    raise ValueError(f"Argument '{key}' is too long.")
                clean[key] = value.strip()
            elif expected == "integer":
                if isinstance(value, bool) or not isinstance(value, int):
                    raise TypeError(f"Argument '{key}' must be an integer.")
                if value < rule.get("minimum", value) or value > rule.get("maximum", value):
                    raise ValueError(f"Argument '{key}' is outside the allowed range.")
                clean[key] = value
            else:
                clean[key] = value
        return clean


# Shared default instance for discovery and validation in later phases.
tool_registry = ToolRegistry()
