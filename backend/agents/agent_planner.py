"""Deterministic, explainable planning for safe multi-step knowledge requests.

This module creates plans only. It does not execute tools, call an LLM, or
change ChatService behavior. Execution and approval controls belong to Phase 10.4.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

try:
    from backend.agents.tool_registry import tool_registry
except Exception:  # Keep the planner importable in isolated tests.
    tool_registry = None


@dataclass(frozen=True)
class AgentPlanStep:
    step_id: str
    tool_name: str
    purpose: str
    arguments: Dict[str, Any]
    depends_on: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class AgentPlan:
    goal: str
    category: str
    rationale: str
    steps: List[AgentPlanStep]
    requires_confirmation: bool = False
    execution_enabled: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "goal": self.goal,
            "category": self.category,
            "rationale": self.rationale,
            "requires_confirmation": self.requires_confirmation,
            "execution_enabled": self.execution_enabled,
            "steps": [
                {
                    "step_id": step.step_id,
                    "tool_name": step.tool_name,
                    "purpose": step.purpose,
                    "arguments": dict(step.arguments),
                    "depends_on": list(step.depends_on),
                }
                for step in self.steps
            ],
        }


class AgentPlanner:
    """Build bounded plans using only registered, read-only knowledge tools."""

    MAX_QUERY_LENGTH = 2000
    MAX_STEPS = 3

    def __init__(self, selector: Optional[Any] = None, registry: Optional[Any] = None):
        if selector is None:
            from backend.agents.tool_selector import intelligent_tool_selector
            selector = intelligent_tool_selector
        self.selector = selector
        self.registry = registry if registry is not None else tool_registry

    def create_plan(self, goal: str) -> AgentPlan:
        if not isinstance(goal, str) or not goal.strip():
            raise ValueError("goal must be a non-empty string")
        normalized_goal = goal.strip()
        if len(normalized_goal) > self.MAX_QUERY_LENGTH:
            raise ValueError(f"goal must be at most {self.MAX_QUERY_LENGTH} characters")

        selection = self.selector.select(normalized_goal)
        tool_name = getattr(selection, "tool_name", None)
        if not isinstance(tool_name, str) or not tool_name:
            raise ValueError("selector did not return a valid tool")

        # The planner must never invent a tool. Validate it against the Phase 10.1 registry.
        if self.registry is None:
            raise RuntimeError("tool registry is unavailable")
        known_tools = getattr(self.registry, "tools", None)
        if isinstance(known_tools, dict) and tool_name not in known_tools:
            raise ValueError(f"tool is not registered: {tool_name}")
        if not isinstance(known_tools, dict):
            # Validate by asking the registry to validate the minimal supported arguments.
            self.registry.validate_arguments(tool_name, {"query": normalized_goal, "limit": 10})

        arguments = {"query": normalized_goal, "limit": 10}
        if hasattr(self.registry, "validate_arguments"):
            arguments = self.registry.validate_arguments(tool_name, arguments)

        category = str(getattr(selection, "category", "general"))
        rationale = str(getattr(selection, "reason", "Selected by the existing intelligent tool selector."))

        steps = [
            AgentPlanStep(
                step_id="step_1",
                tool_name=tool_name,
                purpose=f"Retrieve relevant {category} information for the user's request.",
                arguments=arguments,
            )
        ]
        return AgentPlan(
            goal=normalized_goal,
            category=category,
            rationale=rationale,
            steps=steps[: self.MAX_STEPS],
            requires_confirmation=False,
            execution_enabled=False,
        )


agent_planner = AgentPlanner()
