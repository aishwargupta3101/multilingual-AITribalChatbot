"""Integration layer for the chatbot's knowledge-domain MCP tools."""
from typing import Any, Optional

from backend.config.logger import logger
from backend.mcp.client import MCPClient


class MCPIntegrationService:
    """Manage the MCP client without changing the existing chat pipeline."""

    def __init__(self) -> None:
        self.client = MCPClient()
        self.connected = False

    async def connect(self) -> bool:
        if self.connected:
            return True
        try:
            await self.client.connect()
            self.connected = True
            logger.info("MCP integration connected successfully.")
            return True
        except Exception as exc:
            self.connected = False
            logger.exception("MCP connection failed: %s", exc)
            return False

    async def disconnect(self) -> None:
        try:
            await self.client.close()
        except Exception as exc:
            logger.exception("Error closing MCP integration: %s", exc)
        finally:
            self.connected = False

    async def get_available_tools(self) -> list:
        if not self.connected:
            raise RuntimeError("MCP client is not connected.")
        return await self.client.list_tools()

    async def call_tool(self, tool_name: str, arguments: Optional[dict[str, Any]] = None) -> Any:
        if not self.connected:
            raise RuntimeError("MCP client is not connected.")
        try:
            return await self.client.call_tool(tool_name, arguments or {})
        except Exception as exc:
            logger.exception("MCP tool '%s' failed: %s", tool_name, exc)
            raise

    async def search_education(self, query: str) -> Any:
        return await self.call_tool("search_education", {"query": query})

    async def search_government_schemes(self, query: str) -> Any:
        return await self.call_tool("search_government_schemes", {"query": query})

    async def search_daily_life(self, query: str) -> Any:
        return await self.call_tool("search_daily_life", {"query": query})

    async def search_employment(self, query: str) -> Any:
        return await self.call_tool("search_employment", {"query": query})

    async def search_all_knowledge(self, query: str) -> Any:
        return await self.call_tool("search_all_knowledge", {"query": query})
