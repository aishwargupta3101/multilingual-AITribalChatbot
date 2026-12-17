"""Guarded execution wrapper for registered MCP knowledge tools.

This module is intentionally not wired into ChatService. It provides bounded,
allowlisted execution for Phase 10.4; integration follows after review.
"""
from __future__ import annotations

import asyncio
import inspect
import json
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class ToolExecutionResult:
    success: bool
    tool_name: str
    output: Any = None
    error: Optional[str] = None
    truncated: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "tool_name": self.tool_name,
            "output": self.output,
            "error": self.error,
            "truncated": self.truncated,
        }


class SafeToolExecutor:
    """Execute only approved registry tools through an injected MCP service."""

    DEFAULT_TIMEOUT_SECONDS = 15
    MAX_TIMEOUT_SECONDS = 30
    DEFAULT_MAX_OUTPUT_CHARS = 8000
    MAX_OUTPUT_CHARS = 20000

    def __init__(
        self,
        registry: Any,
        mcp_service: Any,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
        max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS,
        allowed_tools: Optional[set[str]] = None,
    ) -> None:
        if not 1 <= int(timeout_seconds) <= self.MAX_TIMEOUT_SECONDS:
            raise ValueError(f"timeout_seconds must be between 1 and {self.MAX_TIMEOUT_SECONDS}")
        if not 256 <= int(max_output_chars) <= self.MAX_OUTPUT_CHARS:
            raise ValueError(f"max_output_chars must be between 256 and {self.MAX_OUTPUT_CHARS}")
        self.registry = registry
        self.mcp_service = mcp_service
        self.timeout_seconds = int(timeout_seconds)
        self.max_output_chars = int(max_output_chars)
        self.allowed_tools = set(allowed_tools or self._registered_tool_names())

    def _registered_tool_names(self) -> set[str]:
        tools = getattr(self.registry, "tools", None)
        if isinstance(tools, dict):
            return set(tools)
        names = getattr(self.registry, "tool_names", None)
        if isinstance(names, (list, tuple, set)):
            return set(names)
        list_tools = getattr(self.registry, "list_tools", None)
        if callable(list_tools):
            discovered = list_tools()
            return {
                item if isinstance(item, str) else getattr(item, "name", "")
                for item in discovered
            } - {""}
        private_tools = getattr(self.registry, "_tools", None)
        if isinstance(private_tools, dict):
            return set(private_tools)
        raise ValueError("registry must expose tools, tool_names, list_tools(), or _tools")

    @staticmethod
    def _serialize_output(value: Any) -> str:
        try:
            return json.dumps(value, ensure_ascii=False, default=str)
        except Exception:
            return str(value)

    def _bound_output(self, value: Any) -> tuple[Any, bool]:
        serialized = self._serialize_output(value)
        if len(serialized) <= self.max_output_chars:
            return value, False
        clipped = serialized[: self.max_output_chars]
        return {"truncated": True, "content_preview": clipped}, True

    async def execute(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        *,
        confirmed: bool = False,
    ) -> ToolExecutionResult:
        if not isinstance(tool_name, str) or tool_name not in self.allowed_tools:
            return ToolExecutionResult(False, str(tool_name), error="Tool is not allowlisted.")
        if not isinstance(arguments, dict):
            return ToolExecutionResult(False, tool_name, error="Tool arguments must be an object.")

        # Never execute a tool that the registry no longer recognizes.
        try:
            validated = self.registry.validate_arguments(tool_name, arguments)
        except Exception as exc:
            return ToolExecutionResult(False, tool_name, error=f"Argument validation failed: {exc}")

        # Registry metadata may mark a tool as requiring confirmation.
        public_tools = getattr(self.registry, "tools", None)
        if isinstance(public_tools, dict):
            metadata = public_tools.get(tool_name, {})
        else:
            getter = getattr(self.registry, "get_tool", None)
            metadata = getter(tool_name) if callable(getter) else {}
        requires_confirmation = bool(
            metadata.get("requires_confirmation", False)
            if isinstance(metadata, dict) else getattr(metadata, "requires_confirmation", False)
        )
        if requires_confirmation and not confirmed:
            return ToolExecutionResult(False, tool_name, error="Explicit confirmation is required.")

        caller = getattr(self.mcp_service, "call_tool", None)
        if caller is None:
            return ToolExecutionResult(False, tool_name, error="MCP service does not expose call_tool.")

        try:
            result = caller(tool_name, validated)
            if inspect.isawaitable(result):
                result = await asyncio.wait_for(result, timeout=self.timeout_seconds)
            output, truncated = self._bound_output(result)
            return ToolExecutionResult(True, tool_name, output=output, truncated=truncated)
        except asyncio.TimeoutError:
            return ToolExecutionResult(False, tool_name, error="Tool execution timed out.")
        except Exception as exc:
            # Do not expose stack traces or secret-bearing exception context.
            return ToolExecutionResult(False, tool_name, error=f"Tool execution failed: {type(exc).__name__}.")


safe_tool_executor = None
