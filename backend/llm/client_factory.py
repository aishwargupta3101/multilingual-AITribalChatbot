"""Provider factory and request-scoped fallback for general chat.

The public interface remains compatible with LlamaService:
    await llm.ainvoke(messages)
    async for chunk in llm.astream(messages)

Supported general-chat providers in this phase:
- groq: hosted primary provider
- ollama: local provider and optional Groq fallback

Education Gemini remains in its existing dedicated Education client and is
not silently substituted into general chat.
"""
from __future__ import annotations

from typing import Any, AsyncIterator

from backend.config.logger import logger
from backend.config.settings import settings

def _response_text(result: Any) -> str:
    content = getattr(result, "content", "")
    if isinstance(content, str):
        return content.strip()
    return str(content or "").strip()


class ResilientLLM:
    """Try the primary provider on every request, then fall back if needed.

    There is deliberately no process-wide sticky fallback flag: one temporary
    Groq outage must not permanently route all future users to local Ollama.
    """

    def __init__(self, primary: Any, fallback: Any):
        self.primary = primary
        self.fallback = fallback

    async def ainvoke(self, messages):
        try:
            result = await self.primary.ainvoke(messages)
            if not _response_text(result):
                raise RuntimeError("Primary provider returned an empty response.")
            return result
        except Exception as primary_error:
            logger.exception(
                "Primary LLM provider failed; retrying this request with Ollama."
            )
            try:
                result = await self.fallback.ainvoke(messages)
                if not _response_text(result):
                    raise RuntimeError("Fallback provider returned an empty response.")
                logger.warning("LLM request completed using the fallback provider.")
                return result
            except Exception as fallback_error:
                logger.exception("Fallback LLM provider also failed.")
                raise RuntimeError(
                    "All configured LLM providers failed. "
                    f"Primary: {type(primary_error).__name__}; "
                    f"fallback: {type(fallback_error).__name__}."
                ) from fallback_error

    async def astream(self, messages) -> AsyncIterator[Any]:
        primary_chunks = []
        try:
            async for chunk in self.primary.astream(messages):
                if _response_text(chunk):
                    primary_chunks.append(chunk)
            if not primary_chunks:
                raise RuntimeError("Primary provider returned an empty stream.")
            for chunk in primary_chunks:
                yield chunk
            return
        except Exception as exc:
            primary_error = exc
            logger.exception(
                "Primary LLM stream failed; retrying this request with Ollama."
            )

        try:
            yielded = False
            async for chunk in self.fallback.astream(messages):
                if _response_text(chunk):
                    yielded = True
                    yield chunk
            if not yielded:
                raise RuntimeError("Fallback provider returned an empty stream.")
            logger.warning("LLM stream completed using the fallback provider.")
        except Exception as fallback_error:
            logger.exception("Fallback LLM stream also failed.")
            raise RuntimeError(
                "All configured LLM streaming providers failed. "
                f"Primary: {type(primary_error).__name__}; "
                f"fallback: {type(fallback_error).__name__}."
            ) from fallback_error


def _build_provider(provider_name: str):
    provider_name = (provider_name or "").strip().lower()
    if provider_name == "groq":
        from backend.llm.groq_client import GroqLLM
        return GroqLLM()
    if provider_name == "ollama":
        from backend.llm.ollama_client import OllamaLLM
        return OllamaLLM()
    raise ValueError(
        f"Unsupported LLM_PROVIDER={provider_name!r}. "
        "Supported values are 'groq' and 'ollama'."
    )

def create_llm():
    """Create configured primary provider and optional Ollama fallback."""
    provider_name = str(settings.LLM_PROVIDER or "groq").strip().lower()
    fallback_enabled = bool(settings.LLM_FALLBACK_TO_OLLAMA)

    try:
        primary = _build_provider(provider_name)
    except Exception:
        if provider_name == "groq" and fallback_enabled:
            logger.exception(
                "Groq initialization failed; initializing configured Ollama fallback."
            )
            fallback = _build_provider("ollama")
            logger.warning("LLM provider initialized with Ollama fallback only.")
            return fallback
        raise

    logger.info("LLM primary provider initialized: %s", provider_name)

    if provider_name == "groq" and fallback_enabled:
        fallback = _build_provider("ollama")
        logger.info("Ollama fallback is enabled for Groq requests.")
        return ResilientLLM(primary, fallback)

    return primary
llm = create_llm()
