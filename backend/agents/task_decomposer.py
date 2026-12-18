"""Bounded deterministic task decomposition for existing agent plans.

This module converts the existing AgentPlan into validated task records. It does
not call an LLM, execute tools, alter ChatService, or authorize execution.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from backend.agents.agent_planner import AgentPlan, AgentPlanStep
from backend.agents.multi_step_agent import MultiStepAgent


@dataclass(frozen=True)
class DecomposedTask:
    task_id: str
    title: str
    category: str
    tool_name: str
    purpose: str
    arguments: Dict[str, Any]
    depends_on: Tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "title": self.title,
            "category": self.category,
            "tool_name": self.tool_name,
            "purpose": self.purpose,
            "arguments": dict(self.arguments),
            "depends_on": list(self.depends_on),
        }


@dataclass(frozen=True)
class TaskDecomposition:
    goal: str
    category: str
    rationale: str
    tasks: Tuple[DecomposedTask, ...]
    execution_order: Tuple[str, ...]
    requires_confirmation: bool = False
    execution_enabled: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "goal": self.goal,
            "category": self.category,
            "rationale": self.rationale,
            "requires_confirmation": self.requires_confirmation,
            "execution_enabled": self.execution_enabled,
            "execution_order": list(self.execution_order),
            "tasks": [task.to_dict() for task in self.tasks],
        }


class TaskDecomposer:
    """Validate and normalize plans into a small dependency-aware task graph."""

    MAX_TASKS = 3
    MAX_GOAL_LENGTH = 2000

    def __init__(self, agent: Optional[MultiStepAgent] = None) -> None:
        self.agent = agent or MultiStepAgent()

    def decompose(self, goal: str) -> TaskDecomposition:
        if not isinstance(goal, str) or not goal.strip():
            raise ValueError("goal must be a non-empty string")
        normalized = goal.strip()
        if len(normalized) > self.MAX_GOAL_LENGTH:
            raise ValueError(f"goal must be at most {self.MAX_GOAL_LENGTH} characters")
        plan = self.agent.create_plan(normalized)
        return self.from_plan(plan)

    def from_plan(self, plan: AgentPlan) -> TaskDecomposition:
        if not isinstance(plan, AgentPlan):
            raise TypeError("plan must be an AgentPlan")
        if not isinstance(plan.goal, str) or not plan.goal.strip() or len(plan.goal) > self.MAX_GOAL_LENGTH:
            raise ValueError("plan goal is invalid")
        steps = plan.steps
        if not isinstance(steps, list) or not 1 <= len(steps) <= self.MAX_TASKS:
            raise ValueError(f"plan must contain between 1 and {self.MAX_TASKS} tasks")

        if any(not isinstance(step, AgentPlanStep) for step in steps):
            raise TypeError("every plan step must be an AgentPlanStep")
        step_ids = [step.step_id for step in steps]
        if any(not isinstance(value, str) or not value.strip() for value in step_ids):
            raise ValueError("task IDs must be non-empty strings")
        if len(set(step_ids)) != len(step_ids):
            raise ValueError("task IDs must be unique")

        known = set(step_ids)
        completed: set[str] = set()
        tasks: List[DecomposedTask] = []
        order: List[str] = []
        for index, step in enumerate(steps, start=1):
            if not isinstance(step.tool_name, str) or not step.tool_name.strip():
                raise ValueError(f"invalid tool name for task {step.step_id}")
            if not isinstance(step.arguments, dict):
                raise ValueError(f"arguments must be a dictionary for task {step.step_id}")
            dependencies = tuple(step.depends_on or ())
            if len(set(dependencies)) != len(dependencies):
                raise ValueError(f"duplicate dependencies for task {step.step_id}")
            unknown = set(dependencies) - known
            if unknown:
                raise ValueError(f"unknown dependencies for task {step.step_id}: {', '.join(sorted(unknown))}")
            missing = set(dependencies) - completed
            if missing:
                raise ValueError(f"dependency order/cycle error for task {step.step_id}: {', '.join(sorted(missing))}")
            category = plan.category if plan.category != "multi_domain" else self._category_from_purpose(step.purpose)
            tasks.append(DecomposedTask(
                task_id=step.step_id,
                title=f"Task {index}: {category.replace('_', ' ').title()}",
                category=category,
                tool_name=step.tool_name,
                purpose=step.purpose,
                arguments=dict(step.arguments),
                depends_on=dependencies,
            ))
            completed.add(step.step_id)
            order.append(step.step_id)

        return TaskDecomposition(
            goal=plan.goal.strip(),
            category=plan.category,
            rationale=plan.rationale,
            tasks=tuple(tasks),
            execution_order=tuple(order),
            requires_confirmation=plan.requires_confirmation,
            execution_enabled=False,
        )

    @staticmethod
    def _category_from_purpose(purpose: str) -> str:
        text = (purpose or "").casefold()
        for category in ("education", "government", "employment", "daily_life"):
            if category in text:
                return category
        return "general"


task_decomposer = TaskDecomposer()
