"""Explicitly authorized execution for Phase 12.6 task decompositions.

This coordinator is deliberately not connected to public ChatService routes.
Planning/selection is deterministic; execution requires an explicit trusted
caller authorization and confirmation when the decomposition requests it.
"""
from __future__ import annotations
from typing import Any, Dict, List
from backend.agents.safe_tool_executor import SafeToolExecutor

class ToolExecutionManager:
    MAX_TASKS = 3

    def __init__(self, executor: SafeToolExecutor):
        if executor is None:
            raise ValueError("A SafeToolExecutor is required.")
        self.executor = executor

    async def execute_decomposition(self, decomposition: Any, *,
                                    authorized: bool = False,
                                    confirmed: bool = False) -> Dict[str, Any]:
        if not authorized:
            return {"success": False, "error": "Explicit execution authorization is required.",
                    "step_results": []}
        tasks = getattr(decomposition, "tasks", None)
        if not isinstance(tasks, (tuple, list)) or not 1 <= len(tasks) <= self.MAX_TASKS:
            return {"success": False, "error": "Decomposition must contain 1 to 3 tasks.",
                    "step_results": []}
        if bool(getattr(decomposition, "requires_confirmation", False)) and not confirmed:
            return {"success": False, "error": "Explicit confirmation is required.",
                    "step_results": []}
        declared_order = tuple(getattr(decomposition, "execution_order", ()))
        task_ids = [getattr(task, "task_id", None) for task in tasks]
        if len(set(task_ids)) != len(task_ids) or declared_order != tuple(task_ids):
            return {"success": False, "error": "Task order or identifiers are invalid.",
                    "step_results": []}
        completed = set()
        results: List[Dict[str, Any]] = []
        for task in tasks:
            task_id = task.task_id
            dependencies = tuple(getattr(task, "depends_on", ()))
            if set(dependencies) - completed:
                return {"success": False, "error": f"Unmet dependency for {task_id}.",
                        "stopped_at": task_id, "step_results": results}
            outcome = await self.executor.execute(
                task.tool_name, dict(task.arguments), confirmed=confirmed)
            result = outcome.to_dict()
            result["step_id"] = task_id
            results.append(result)
            if not result["success"]:
                return {"success": False, "error": result.get("error"),
                        "stopped_at": task_id, "step_results": results}
            completed.add(task_id)
        return {"success": True, "step_results": results}
