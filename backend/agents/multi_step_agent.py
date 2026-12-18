"""Bounded multi-step planning and sequential orchestration for knowledge tools.

Plans are limited to registered read-only knowledge tools. Execution is explicit:
call run(plan) only from a trusted application workflow after the plan is reviewed.
This module is not connected to ChatService or public routes in this phase.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional

from backend.agents.agent_planner import AgentPlan, AgentPlanStep, AgentPlanner
from backend.agents.tool_selector import (
    _CATEGORY_TERMS,
    _CATEGORY_TO_TOOL,
)


@dataclass(frozen=True)
class MultiStepExecution:
    success: bool
    goal: str
    step_results: List[Dict[str, Any]] = field(default_factory=list)
    stopped_at: Optional[str] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "goal": self.goal,
            "step_results": [dict(item) for item in self.step_results],
            "stopped_at": self.stopped_at,
            "error": self.error,
        }


class MultiStepAgent:
    """Create and execute a small ordered plan using the existing safe executor."""

    MAX_STEPS = 3
    MAX_GOAL_LENGTH = 2000

    def __init__(
        self,
        planner: Optional[AgentPlanner] = None,
        executor: Optional[Any] = None,
        registry: Optional[Any] = None,
    ) -> None:
        self.planner = planner or AgentPlanner()
        self.registry = registry or self.planner.registry
        self.executor = executor
        if self.registry is None:
            raise RuntimeError("tool registry is unavailable")

    def create_plan(self, goal: str) -> AgentPlan:
        if not isinstance(goal, str) or not goal.strip():
            raise ValueError("goal must be a non-empty string")
        goal = goal.strip()
        if len(goal) > self.MAX_GOAL_LENGTH:
            raise ValueError(f"goal must be at most {self.MAX_GOAL_LENGTH} characters")

        # Find distinct requested knowledge domains using the same vocabulary and
        # priority as Phase 10.2. This keeps routing deterministic and explainable.
        lowered = goal.casefold()
        selected = []
        for category, terms in _CATEGORY_TERMS:
            matched = tuple(term for term in terms if term.casefold() in lowered)
            if matched:
                tool_name = _CATEGORY_TO_TOOL[category]
                if self.registry.get_tool(tool_name) is not None:
                    selected.append((category, tool_name, matched))
            if len(selected) >= self.MAX_STEPS:
                break

        if not selected:
            return self.planner.create_plan(goal)

        steps = []
        for index, (category, tool_name, matched) in enumerate(selected, start=1):
            arguments = self.registry.validate_arguments(
                tool_name, {"query": goal, "limit": 10}
            )
            steps.append(
                AgentPlanStep(
                    step_id=f"step_{index}",
                    tool_name=tool_name,
                    purpose=f"Retrieve {category} information; matched terms: {', '.join(matched)}.",
                    arguments=arguments,
                    depends_on=[f"step_{index - 1}"] if index > 1 else [],
                )
            )

        categories = [item[0] for item in selected]
        return AgentPlan(
            goal=goal,
            category="multi_domain" if len(categories) > 1 else categories[0],
            rationale=(
                "Created an ordered plan from the Phase 10.2 category vocabulary: "
                + ", ".join(categories)
            ),
            steps=steps,
            requires_confirmation=False,
            execution_enabled=False,
        )

    def authorize(self, plan: AgentPlan) -> AgentPlan:
        """Return an execution-enabled copy after a trusted caller approves it."""
        if not isinstance(plan, AgentPlan):
            raise TypeError("plan must be an AgentPlan")
        return replace(plan, execution_enabled=True)

    async def run(self, plan: AgentPlan, *, confirmed: bool = False) -> MultiStepExecution:
        if self.executor is None:
            raise RuntimeError("safe tool executor is required to run a plan")
        if not isinstance(plan, AgentPlan):
            raise TypeError("plan must be an AgentPlan")
        if not plan.execution_enabled:
            raise PermissionError("plan execution is disabled; authorize the plan first")
        if plan.requires_confirmation and not confirmed:
            raise PermissionError("explicit confirmation is required for this plan")
        if not plan.steps or len(plan.steps) > self.MAX_STEPS:
            raise ValueError(f"plan must contain between 1 and {self.MAX_STEPS} steps")

        completed = set()
        results: List[Dict[str, Any]] = []
        for step in plan.steps:
            missing = set(step.depends_on) - completed
            if missing:
                return MultiStepExecution(
                    False, plan.goal, results, stopped_at=step.step_id,
                    error=f"Unmet dependency: {', '.join(sorted(missing))}",
                )
            outcome = await self.executor.execute(
                step.tool_name, dict(step.arguments), confirmed=confirmed
            )
            result_dict = outcome.to_dict() if hasattr(outcome, "to_dict") else {
                "success": bool(getattr(outcome, "success", False)),
                "tool_name": step.tool_name,
                "output": getattr(outcome, "output", None),
                "error": getattr(outcome, "error", None),
            }
            result_dict["step_id"] = step.step_id
            results.append(result_dict)
            if not result_dict.get("success"):
                return MultiStepExecution(
                    False, plan.goal, results, stopped_at=step.step_id,
                    error=result_dict.get("error") or "Step execution failed.",
                )
            completed.add(step.step_id)

        return MultiStepExecution(True, plan.goal, results)


multi_step_agent = None
