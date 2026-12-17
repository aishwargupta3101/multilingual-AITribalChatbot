import asyncio
import os
import sys
from pathlib import Path
from contextlib import AsyncExitStack
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from backend.config.settings import settings

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class MCPClient:
    def __init__(self):
        self.session = None
        self.exit_stack = AsyncExitStack()

    async def _connect(self):
        server_params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "backend.mcp.server"],
            env=os.environ.copy(),
            cwd=str(PROJECT_ROOT),
        )
        read, write = await self.exit_stack.enter_async_context(stdio_client(server_params))
        self.session = await self.exit_stack.enter_async_context(ClientSession(read, write))
        await self.session.initialize()

    async def connect(self):
        """Start the configured local MCP server within a bounded time."""
        if self.session is not None:
            return
        try:
            await asyncio.wait_for(
                self._connect(),
                timeout=max(0.01, float(settings.MCP_CONNECT_TIMEOUT_SECONDS)),
            )
        except asyncio.TimeoutError as exc:
            await self.close()
            raise TimeoutError("MCP server connection timed out.") from exc
        except BaseException:
            await self.close()
            raise

    async def list_tools(self):
        if self.session is None:
            raise RuntimeError("MCP client is not connected.")
        try:
            response = await asyncio.wait_for(
                self.session.list_tools(),
                timeout=max(0.01, float(settings.MCP_LIST_TOOLS_TIMEOUT_SECONDS)),
            )
            return response.tools
        except asyncio.TimeoutError as exc:
            raise TimeoutError("MCP list-tools request timed out.") from exc

    async def call_tool(self, tool_name, arguments=None):
        if self.session is None:
            raise RuntimeError("MCP client is not connected.")
        if not isinstance(tool_name, str) or not tool_name.strip():
            raise ValueError("MCP tool_name must be a non-empty string.")
        if arguments is not None and not isinstance(arguments, dict):
            raise TypeError("MCP tool arguments must be a dictionary.")
        try:
            return await asyncio.wait_for(
                self.session.call_tool(tool_name, arguments or {}),
                timeout=max(0.01, float(settings.MCP_TOOL_TIMEOUT_SECONDS)),
            )
        except asyncio.TimeoutError as exc:
            raise TimeoutError(f"MCP tool '{tool_name}' timed out.") from exc

    async def close(self):
        """Close all transport contexts and reset the stack for safe reuse."""
        stack, self.exit_stack = self.exit_stack, AsyncExitStack()
        self.session = None
        try:
            await stack.aclose()
        except Exception:
            # Cleanup must not hide the original connection/tool failure.
            pass
