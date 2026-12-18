"""Bounded advanced-reasoning strategy selection for the AI Tribal Chatbot.

This module selects a concise problem-solving strategy and verification checks.
It does not expose private chain-of-thought, call an LLM, execute tools, or alter
ChatService behavior. The returned guidance can be added to a model prompt by a
caller while keeping the user's request and existing provider routing intact.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class ReasoningPlan:
    strategy: str
    complexity: str
    rationale: str
    steps: Tuple[str, ...]
    verification: Tuple[str, ...]
    needs_evidence: bool = False
    needs_clarification: bool = False

    def to_dict(self) -> dict:
        return {
            "strategy": self.strategy,
            "complexity": self.complexity,
            "rationale": self.rationale,
            "steps": list(self.steps),
            "verification": list(self.verification),
            "needs_evidence": self.needs_evidence,
            "needs_clarification": self.needs_clarification,
        }

    def to_prompt_context(self) -> str:
        """Return safe task guidance, never private reasoning or hidden analysis."""
        steps = "\n".join(f"{i}. {step}" for i, step in enumerate(self.steps, 1))
        checks = "\n".join(f"- {item}" for item in self.verification)
        return (
            "Use this problem-solving approach; provide only a concise explanation "
            "of the method and conclusion, not private chain-of-thought.\n"
            f"Approach: {self.strategy} ({self.complexity} complexity).\n"
            f"Steps:\n{steps}\n"
            f"Verify before answering:\n{checks}"
        )


class AdvancedReasoningEngine:
    """Deterministically select bounded reasoning strategies for user tasks."""

    MAX_QUERY_LENGTH = 8000
    MAX_STEPS = 5

    _COMPARISON = ("compare", "comparison", "versus", " vs ", "difference between", "pros and cons")
    _MULTI_HOP = ("step by step", "in stages", "end to end", "from scratch", "roadmap", "plan", "workflow")
    _MATH = ("calculate", "solve", "equation", "proof", "derive", "mathematical", "probability")
    _RESEARCH = ("research", "sources", "evidence", "latest", "current", "cite", "citation")
    _DECISION = ("should i", "which is better", "recommend", "decide", "best option", "trade-off", "tradeoff")

    def analyze(self, query: str, *, intent: str = "general", context_turns: int = 0) -> ReasoningPlan:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")
        normalized = query.strip()
        if len(normalized) > self.MAX_QUERY_LENGTH:
            raise ValueError(f"query must be at most {self.MAX_QUERY_LENGTH} characters")
        if not isinstance(context_turns, int) or context_turns < 0:
            raise ValueError("context_turns must be a non-negative integer")

        text = normalized.casefold()
        intent_key = str(intent or "general").casefold()
        matches = {
            "comparison": self._has(text, self._COMPARISON),
            "multi_hop": self._has(text, self._MULTI_HOP),
            "mathematical": self._has(text, self._MATH) or intent_key in {"math", "mathematics"},
            "evidence_based": self._has(text, self._RESEARCH) or intent_key in {"research", "web_research"},
            "decision": self._has(text, self._DECISION) or intent_key in {"decision", "recommendation"},
        }
        active = [name for name, found in matches.items() if found]
        if len(active) >= 2 or context_turns >= 4 or len(normalized) >= 700:
            complexity = "high"
        elif active or context_turns >= 2 or len(normalized) >= 250:
            complexity = "moderate"
        else:
            complexity = "low"

        if matches["mathematical"]:
            strategy = "mathematical"
            rationale = "The request contains a calculation, derivation, proof, or math intent."
            steps = ("Identify known values and the exact target.", "Choose the relevant formula or method.", "Work through the calculation carefully.", "Check units, assumptions, and the result.")
            verification = ("Recalculate independently where practical.", "Check units, signs, boundary cases, and rounding.")
        elif matches["comparison"]:
            strategy = "comparative"
            rationale = "The request asks to compare alternatives or trade-offs."
            steps = ("Identify the alternatives and decision criteria.", "Compare each alternative against the same criteria.", "Separate verified facts from assumptions.", "Summarize trade-offs and state a conditional conclusion.")
            verification = ("Use consistent criteria for every option.", "Do not invent missing prices, features, or evidence.")
        elif matches["evidence_based"]:
            strategy = "evidence_based"
            rationale = "The request depends on evidence or externally verifiable information."
            steps = ("Clarify the precise question and time scope.", "Identify the evidence needed to answer it.", "Separate sourced facts from inference.", "Reconcile conflicting evidence and state uncertainty.")
            verification = ("Check source relevance and recency.", "Support factual claims with sources when available.", "Flag information that could not be verified.")
        elif matches["decision"]:
            strategy = "decision_analysis"
            rationale = "The request asks for a recommendation or choice."
            steps = ("Define the objective and constraints.", "Identify viable options and evaluation criteria.", "Assess benefits, costs, risks, and uncertainty.", "Give a recommendation with its assumptions.")
            verification = ("Check that the recommendation follows the stated priorities.", "Make important assumptions and risks explicit.")
        elif matches["multi_hop"] or complexity == "high":
            strategy = "multi_step_analysis"
            rationale = "The request contains multiple dependent parts or substantial context."
            steps = ("Restate the goal and constraints.", "Break the task into bounded subproblems.", "Resolve dependencies in a logical order.", "Combine results without duplicating or contradicting them.", "Validate the final result against the original goal.")
            verification = ("Check that every requested part is addressed.", "Check dependencies and consistency across steps.", "Distinguish confirmed results from assumptions.")
        else:
            strategy = "direct"
            rationale = "The request can be answered directly without additional orchestration."
            steps = ("Identify the exact question.", "Answer it clearly and check factual consistency.")
            verification = ("Ensure the answer addresses the user's actual request.",)

        needs_clarification = self._has(text, ("something", "somehow", "it", "that thing")) and len(normalized.split()) <= 5
        return ReasoningPlan(
            strategy=strategy,
            complexity=complexity,
            rationale=rationale,
            steps=steps[: self.MAX_STEPS],
            verification=verification,
            needs_evidence=matches["evidence_based"],
            needs_clarification=needs_clarification,
        )

    @staticmethod
    def _has(text: str, cues: Tuple[str, ...]) -> bool:
        return any(cue in text for cue in cues)


advanced_reasoning_engine = AdvancedReasoningEngine()
