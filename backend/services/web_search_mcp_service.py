"""Reliable optional Brave Search MCP client. Failures never block normal chat."""
from __future__ import annotations
import asyncio, html, json, os, re
from typing import Any
from urllib.parse import urlparse
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from backend.config.logger import logger
from backend.config.settings import settings

_NEWS_TERMS = ("news", "headline", "headlines", "breaking", "current affairs", "latest update", "latest updates", "today's", "today", "this morning")


def _is_news_query(query: str) -> bool:
    q = (query or "").casefold()
    return any(term in q for term in _NEWS_TERMS)


def _prepare_search_query(query: str) -> str:
    query = (query or "").strip()
    if not _is_news_query(query):
        return query
    region = "India" if any(term in query.casefold() for term in ("india", "indian")) else ""
    return f"{query.rstrip('?!.,')} {region} latest news reports individual articles headlines".strip()


def _collect_result_items(value: Any) -> list[dict[str, str]]:
    """Normalize supported nested Brave/MCP response structures."""
    items: list[dict[str, str]] = []
    ignored = {"title", "name", "url", "link", "description", "snippet", "content"}
    def visit(node: Any) -> None:
        if isinstance(node, dict):
            title = node.get("title") or node.get("name")
            url = node.get("url") or node.get("link")
            snippet = node.get("description") or node.get("snippet") or node.get("content")
            if isinstance(url, str):
                parsed = urlparse(url.strip())
                if parsed.scheme in {"http", "https"} and parsed.netloc:
                    items.append({"title": str(title or url).strip(), "url": url.strip(), "snippet": str(snippet or "").strip()})
            for key, child in node.items():
                if key not in ignored:
                    visit(child)
        elif isinstance(node, list):
            for child in node:
                visit(child)
    visit(value)
    output, seen = [], set()
    for item in items:
        if item["url"] not in seen:
            seen.add(item["url"])
            output.append(item)
    return output


def _article_score(item: dict[str, str]) -> int:
    parsed = urlparse(item.get("url", "")); path = parsed.path.strip("/")
    title = item.get("title", "").casefold(); snippet = item.get("snippet", "").casefold()
    score = 0
    if path:
        segments = [part for part in path.split("/") if part]
        score += min(len(segments), 5) * 3 + (5 if len(segments) >= 3 else 0)
        if re.search(r"/(live|article|articles|news|story|stories|[0-9]{4})", "/" + path, re.I): score += 3
    else: score -= 12
    if any(word in title for word in ("latest news", "news home", "top headlines", "india news")): score -= 8
    if len(title.split()) >= 7 and not any(word in title for word in ("latest news", "top headlines")): score += 3
    if len(snippet) > 100: score += 2
    if "..." in snippet or "..." in title: score -= 1
    return score


class WebSearchMCPService:
    def __init__(self) -> None:
        self.enabled = bool(settings.WEB_SEARCH_ENABLED and settings.BRAVE_SEARCH_API_KEY.strip())

    def _server_params(self) -> StdioServerParameters:
        command = settings.WEB_SEARCH_MCP_COMMAND.strip() or "npx"
        try: args = json.loads(settings.WEB_SEARCH_MCP_ARGS)
        except (TypeError, json.JSONDecodeError) as exc: raise RuntimeError("WEB_SEARCH_MCP_ARGS must be a JSON array.") from exc
        if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
            raise RuntimeError("WEB_SEARCH_MCP_ARGS must be a JSON array of strings.")
        env = os.environ.copy(); env["BRAVE_API_KEY"] = settings.BRAVE_SEARCH_API_KEY.strip()
        return StdioServerParameters(command=command, args=args, env=env)

    async def _search_once(self, search_query: str, limit: int) -> tuple[str, list[str]]:
        async with stdio_client(self._server_params()) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools_result = await session.list_tools()
                search_tool = next((tool for tool in tools_result.tools if tool.name == "brave_web_search"), None)
                if search_tool is None:
                    logger.warning("Brave Search MCP server did not expose brave_web_search.")
                    return "", []
                schema = getattr(search_tool, "inputSchema", {}) or {}
                properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
                arguments: dict[str, Any] = {"query": search_query}
                if "count" in properties: arguments["count"] = limit
                elif "limit" in properties: arguments["limit"] = limit
                result = await session.call_tool(search_tool.name, arguments)
                structured = getattr(result, "structuredContent", None)
                text_blocks = [block.text for block in (getattr(result, "content", []) or []) if getattr(block, "type", None) == "text" and isinstance(getattr(block, "text", None), str)]
                records = _collect_result_items(structured) if structured is not None else []
                if not records:
                    for raw in text_blocks:
                        try: records.extend(_collect_result_items(json.loads(raw)))
                        except (json.JSONDecodeError, TypeError): continue
                normalized, seen = [], set()
                for item in records:
                    url = item["url"].strip(); parsed = urlparse(url)
                    if url in seen or parsed.scheme not in {"http", "https"} or not parsed.netloc: continue
                    seen.add(url)
                    normalized.append({"title": html.unescape(item["title"]).strip() or url, "url": url, "snippet": re.sub(r"\s+", " ", html.unescape(item["snippet"])).strip()})
                if _is_news_query(search_query): normalized.sort(key=_article_score, reverse=True)
                normalized = normalized[:limit]
                if not normalized:
                    logger.warning("Brave returned no parseable result records; ignoring unstructured text fallback.")
                    return "", []
                context, sources = [], []
                for index, item in enumerate(normalized, 1):
                    context.append(f"[{index}] {item['title']}\nURL: {item['url']}\nSnippet: {item['snippet'] or 'No snippet provided.'}")
                    sources.append(f"Web: {item['title']} — {item['url']}")
                return "\n\n".join(context), sources

    async def search(self, query: str, limit: int | None = None) -> tuple[str, list[str]]:
        """Bounded search with timeout/retry; always degrades to ('', [])."""
        if not self.enabled or not isinstance(query, str) or not query.strip(): return "", []
        try: result_limit = max(1, min(int(limit or settings.WEB_SEARCH_MAX_RESULTS), 10))
        except (TypeError, ValueError): result_limit = max(1, min(int(settings.WEB_SEARCH_MAX_RESULTS), 10))
        search_query = _prepare_search_query(query)
        timeout = max(0.01, float(getattr(settings, "WEB_SEARCH_TIMEOUT_SECONDS", 30.0)))
        retries = max(0, min(int(getattr(settings, "WEB_SEARCH_RETRIES", 1)), 3))
        delay = max(0.0, float(getattr(settings, "WEB_SEARCH_RETRY_DELAY_SECONDS", 0.5)))
        for attempt in range(retries + 1):
            try:
                context, sources = await asyncio.wait_for(self._search_once(search_query, result_limit), timeout=timeout)
                if context and sources:
                    max_chars = max(500, int(settings.WEB_SEARCH_MAX_CONTEXT_CHARS))
                    return context[:max_chars], sources
                if attempt < retries:
                    logger.warning("Brave Search returned no usable results (attempt %s/%s).", attempt + 1, retries + 1)
                    if delay: await asyncio.sleep(delay * (attempt + 1))
                    continue
                return "", []
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Brave Search attempt %s/%s failed: %s", attempt + 1, retries + 1, exc, exc_info=True)
                if attempt < retries:
                    if delay: await asyncio.sleep(delay * (attempt + 1))
                    continue
        logger.error("Brave Search unavailable after retries; continuing without web context.")
        return "", []


web_search_mcp_service = WebSearchMCPService()
