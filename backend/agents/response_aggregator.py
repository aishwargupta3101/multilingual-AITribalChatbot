"""Deterministic aggregation of multi-step tool results.

This component formats only returned tool data. It does not call an LLM and does
not infer facts that are absent from tool results.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List


class ResponseAggregator:
    MAX_ITEMS = 3
    MAX_TEXT_CHARS = 12000

    @staticmethod
    def _to_text(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, str):
            return value
        try:
            return json.dumps(value, ensure_ascii=False, default=str)
        except Exception:
            return str(value)

    def aggregate(self, execution: Any) -> Dict[str, Any]:
        if hasattr(execution, "to_dict"):
            execution = execution.to_dict()
        if not isinstance(execution, dict):
            raise TypeError("execution must be a dictionary or expose to_dict()")

        raw_results = execution.get("step_results", [])
        if not isinstance(raw_results, list):
            raise ValueError("step_results must be a list")

        results: List[Dict[str, Any]] = []
        sections: List[str] = []
        for item in raw_results[: self.MAX_ITEMS]:
            if not isinstance(item, dict):
                continue
            tool_name = str(item.get("tool_name") or item.get("step_id") or "knowledge_tool")
            success = bool(item.get("success"))
            output = item.get("output")
            text = self._to_text(output)
            if len(text) > self.MAX_TEXT_CHARS:
                text = text[: self.MAX_TEXT_CHARS] + "… [content clipped]"
            results.append({
                "tool_name": tool_name,
                "success": success,
                "output": output,
                "error": item.get("error"),
            })
            if success and text:
                sections.append(f"[{tool_name}]\n{text}")

        successful = sum(1 for item in results if item["success"])
        failed = len(results) - successful
        overall_success = bool(execution.get("success")) and failed == 0

        if sections:
            response = "\n\n".join(sections)
        elif execution.get("error"):
            response = "I couldn't complete the requested knowledge search. " + str(execution["error"])
        else:
            response = "No usable information was returned by the knowledge tools."

        if not overall_success and successful:
            response += "\n\nSome steps did not complete successfully; the information above may be incomplete."

        if len(response) > self.MAX_TEXT_CHARS * self.MAX_ITEMS:
            response = response[: self.MAX_TEXT_CHARS * self.MAX_ITEMS] + "… [response clipped]"

        return {
            "success": overall_success,
            "goal": str(execution.get("goal", "")),
            "response": response,
            "successful_steps": successful,
            "failed_steps": failed,
            "step_results": results,
        }


response_aggregator = ResponseAggregator()
