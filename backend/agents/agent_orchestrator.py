"""Cost-aware orchestration over existing intent and knowledge-agent components.

This module does not create provider clients or invoke an LLM for routing.
Simple requests remain on ChatService's existing path. Multi-domain knowledge
plans are executed only when the caller explicitly authorizes execution.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from backend.agents.agent_audit import AgentAuditLogger, agent_audit_logger
from backend.agents.multi_step_agent import MultiStepAgent


@dataclass(frozen=True)
class OrchestrationDecision:
    strategy: str
    specialist: str
    reason: str
    should_execute_knowledge_tools: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy": self.strategy,
            "specialist": self.specialist,
            "reason": self.reason,
            "should_execute_knowledge_tools": self.should_execute_knowledge_tools,
        }


_SPECIALISTS = {
    "coding": "coding_specialist",
    "math": "reasoning_specialist",
    "reasoning": "reasoning_specialist",
    "research": "research_specialist",
    "data_analysis": "data_analysis_specialist",
    "education": "education_specialist",
    "government": "knowledge_specialist",
    "employment": "knowledge_specialist",
    "daily_life": "knowledge_specialist",
}


class AgentOrchestrator:
    """Select a bounded execution strategy without duplicating intent routing."""

    def __init__(self, multi_step_agent: Optional[MultiStepAgent] = None,
                 audit_logger: Optional[AgentAuditLogger] = None) -> None:
        self.multi_step_agent = multi_step_agent or MultiStepAgent()
        self.audit_logger = audit_logger or agent_audit_logger

    @staticmethod
    def _value(intent: Any, name: str, default: str = "") -> str:
        value = getattr(intent, name, default)
        return value if isinstance(value, str) else default

    def decide(self, question: str, intent: Any) -> OrchestrationDecision:
        if not isinstance(question, str) or not question.strip():
            raise ValueError("question must be a non-empty string")
        task_kind = self._value(intent, "task_kind", "general").casefold()
        domain = self._value(intent, "knowledge_domain", "").casefold()
        # Detect multi-domain knowledge work before selecting a single specialist.
        # This allows a question tagged as education to coordinate education + jobs.
        if domain in {"education", "government", "employment", "daily_life"}:
            plan = self.multi_step_agent.create_plan(question)
            if len(plan.steps) > 1:
                return OrchestrationDecision(
                    "multi_domain_knowledge", "knowledge_coordinator",
                    "Multiple registered knowledge domains matched the request.", True,
                )
            return OrchestrationDecision(
                "existing_chat_path", "knowledge_specialist",
                "Single-domain knowledge requests remain on the existing ChatService/MCP path.",
            )
        specialist = _SPECIALISTS.get(task_kind) or _SPECIALISTS.get(domain) or "generalist"
        if specialist != "generalist":
            return OrchestrationDecision(
                "specialist_route", specialist,
                f"Existing intent classification selected task kind '{task_kind}'.",
            )
        return OrchestrationDecision(
            "existing_chat_path", "generalist",
            "No specialist or multi-domain coordination is required.",
        )

    async def execute_knowledge_plan(self, question: str, *, authorized: bool = False,
                                     confirmed: bool = False) -> dict[str, Any]:
        if not authorized:
            self.audit_logger.record("orchestration_blocked", goal=question,
                                     details={"reason": "explicit_authorization_missing"})
            return {"success": False, "blocked": True,
                    "error": "Explicit authorization is required before tool execution."}
        plan = self.multi_step_agent.create_plan(question)
        authorized_plan = self.multi_step_agent.authorize(plan)
        self.audit_logger.record("orchestration_started", goal=question,
                                 details={"plan": authorized_plan.to_dict()})
        result = await self.multi_step_agent.run(authorized_plan, confirmed=confirmed)
        result_dict = result.to_dict()
        self.audit_logger.record("orchestration_finished", goal=question,
                                 details={"success": result_dict.get("success"),
                                          "step_count": len(result_dict.get("step_results", []))})
        return result_dict


agent_orchestrator = AgentOrchestrator()
