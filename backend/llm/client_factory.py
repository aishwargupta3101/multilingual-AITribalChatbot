"""Task-aware model selection and request-scoped provider fallback.

Task profiles are opt-in: when a profile environment variable is absent,
the existing configured default model is used. No LLM call is made for routing.
"""
from __future__ import annotations

import os
from typing import Any, AsyncIterator

from backend.config.logger import logger
from backend.config.settings import settings


def _response_text(result: Any) -> str:
    content = getattr(result, "content", "")
    if isinstance(content, str):
        return content.strip()
    return str(content or "").strip()


def _message_text(messages: Any) -> str:
    """Use only the latest user turn; system prompts must not bias routing."""
    for message in reversed(list(messages or [])):
        role = getattr(message, "type", "")
        if isinstance(message, dict):
            role = message.get("role", role)
            content = message.get("content", "")
        else:
            content = getattr(message, "content", message if isinstance(message, str) else "")
        if role not in {"human", "user"}:
            continue
        if isinstance(content, list):
            content = " ".join(
                str(item.get("text", "")) if isinstance(item, dict) else str(item)
                for item in content
            )
        return content.lower() if isinstance(content, str) else str(content).lower()
    return ""


class TaskModelSelector:
    """Small deterministic classifier; model profiles are configured separately."""
    PROFILES = ("coding", "research", "reasoning", "simple", "general")

    def select(self, messages: Any) -> str:
        text = _message_text(messages)
        coding = ("traceback", "stack trace", "debug", "fix this code", "write code",
                  "implement", "python", "javascript", "java", "function", "class ",
                  "api endpoint", "unit test", "refactor", "compile error")
        research = ("research", "literature review", "compare sources", "citations",
                    "references", "latest developments", "evidence", "academic paper")
        reasoning = ("prove that", "derive", "step by step", "multi-step", "optimize",
                     "algorithm", "system design", "architecture", "analyze in depth",
                     "complex reasoning", "trade-off", "tradeoff")
        simple = ("hi", "hello", "hey", "thanks", "thank you", "good morning",
                  "good evening", "what is", "define ", "meaning of")
        if any(term in text for term in coding):
            return "coding"
        if any(term in text for term in research):
            return "research"
        if any(term in text for term in reasoning):
            return "reasoning"
        # Keep this conservative: short greetings/definitions only.
        latest = text.strip().splitlines()[-1] if text.strip() else ""
        if len(latest) <= 120 and any(latest.startswith(term) for term in simple):
            return "simple"
        return "general"


class ResilientLLM:
    """Try primary on every request, then fallback without sticky provider state."""
    def __init__(self, primary: Any, fallback: Any = None):
        self.primary = primary
        self.fallback = fallback

    async def ainvoke(self, messages):
        try:
            result = await self.primary.ainvoke(messages)
            if not _response_text(result):
                raise RuntimeError("Primary provider returned an empty response.")
            return result
        except Exception as primary_error:
            if self.fallback is None:
                raise
            logger.exception("Primary LLM provider failed; retrying this request with fallback.")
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
            if self.fallback is None:
                raise
            primary_error = exc
            logger.exception("Primary LLM stream failed; retrying this request with fallback.")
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


def _build_provider(provider_name: str, model: str | None = None):
    provider_name = (provider_name or "").strip().lower()
    if provider_name == "groq":
        from backend.llm.groq_client import GroqLLM
        return GroqLLM(model=model)
    if provider_name == "gemini":
        from backend.llm.gemini_fallback_client import GeminiFallbackLLM
        return GeminiFallbackLLM(
            model=model or settings.EDUCATION_GEMINI_MODEL,
            api_key=settings.EDUCATION_GEMINI_API_KEY,
        )
    raise ValueError(
        f"Unsupported LLM_PROVIDER={provider_name!r}. "
        "Supported values are 'groq' and 'gemini'."
    )


class TaskAwareLLM:
    """Select an immutable model-bound client per request; cache clients by model."""
    ENV_PREFIX = {"groq": "GROQ_MODEL"}

    def __init__(self, default_router: Any, provider_name: str, default_model: str,
                 fallback: Any = None, selector: Any = None, provider_builder: Any = None):
        self.default_router = default_router
        self.provider_name = provider_name
        self.default_model = default_model
        self.fallback = fallback
        self.selector = selector or TaskModelSelector()
        self.provider_builder = provider_builder or _build_provider
        self._routers: dict[str, Any] = {}

    def selected_profile(self, messages) -> str:
        return self.selector.select(messages)

    def _router_for(self, messages):
        profile = self.selected_profile(messages)
        env_name = f"{self.ENV_PREFIX[self.provider_name]}_{profile.upper()}"
        selected_model = os.getenv(env_name, "").strip()
        if not selected_model or selected_model == self.default_model:
            return self.default_router, profile, self.default_model
        if selected_model not in self._routers:
            try:
                primary = self.provider_builder(self.provider_name, selected_model)
            except Exception:
                if self.fallback is None:
                    raise
                logger.exception(
                    "Task-specific provider initialization failed; using configured fallback for this request."
                )
                return self.fallback, profile, "fallback"
            self._routers[selected_model] = ResilientLLM(primary, self.fallback)
        return self._routers[selected_model], profile, selected_model

    async def ainvoke(self, messages):
        router, profile, model = self._router_for(messages)
        logger.info("Task model route | profile=%s | provider=%s | model=%s",
                    profile, self.provider_name, model)
        return await router.ainvoke(messages)

    async def astream(self, messages) -> AsyncIterator[Any]:
        router, profile, model = self._router_for(messages)
        logger.info("Task model stream route | profile=%s | provider=%s | model=%s",
                    profile, self.provider_name, model)
        async for chunk in router.astream(messages):
            yield chunk


def create_llm():
    """Create Groq primary with an optional hosted Gemini general-chat fallback."""
    provider_name = str(os.getenv("LLM_PROVIDER", settings.LLM_PROVIDER or "groq")).strip().lower()
    if provider_name != "groq":
        raise ValueError("General chat must use Groq as its configured primary provider.")

    try:
        primary = _build_provider("groq")
    except Exception:
        logger.exception("Groq primary initialization failed; attempting Gemini as a temporary sole provider.")
        try:
            return _build_provider("gemini")
        except Exception:
            logger.exception("Gemini fallback initialization also failed.")
            raise

    fallback = None
    fallback_enabled = os.getenv("LLM_FALLBACK_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}
    if fallback_enabled:
        try:
            fallback = _build_provider("gemini")
            logger.info("Google Gemini API is configured as the general-chat cloud fallback.")
        except Exception:
            logger.exception("Gemini fallback unavailable; continuing with Groq primary only.")

    default_router = ResilientLLM(primary, fallback) if fallback else primary
    default_model = (getattr(primary, "model", "") or "").strip()
    if default_model:
        logger.info("Task-aware Groq model routing enabled; unconfigured profiles use default model.")
        return TaskAwareLLM(default_router, "groq", default_model, fallback)
    return default_router


llm = create_llm()
