"""Phase 11.1.1: provider-injected LLM bridge for website design specs.

The caller supplies an existing async LLM client exposing ``ainvoke``.
This avoids constructing another provider client or changing global app setup.
"""
from __future__ import annotations

import asyncio
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from backend.services.website_design_intelligence import (
    WebsiteDesignValidationError,
    build_design_prompt,
    parse_design_spec,
)

DEFAULT_SYSTEM_MESSAGE = (
    "You produce structured website design specifications. "
    "Follow the user's design brief and return only the requested JSON."
)


class WebsiteDesignGenerationError(RuntimeError):
    """Raised when the configured LLM cannot produce a valid design spec."""


def _message_text(response: Any) -> str:
    content = getattr(response, "content", response)
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        chunks = []
        for part in content:
            if isinstance(part, str):
                chunks.append(part)
            elif isinstance(part, dict) and isinstance(part.get("text"), str):
                chunks.append(part["text"])
        return "".join(chunks).strip()
    raise WebsiteDesignGenerationError("The LLM returned an unsupported response format.")


async def generate_design_spec(llm: Any, user_request: str, *, timeout_seconds: float = 90.0) -> dict:
    """Generate and validate a design spec using an injected existing LLM client.

    No API key is read here; provider configuration remains owned by the app.
    """
    if llm is None or not callable(getattr(llm, "ainvoke", None)):
        raise WebsiteDesignGenerationError("A configured async LLM client with ainvoke() is required.")
    if not isinstance(timeout_seconds, (int, float)) or timeout_seconds <= 0 or timeout_seconds > 300:
        raise ValueError("timeout_seconds must be greater than 0 and at most 300.")

    prompt = build_design_prompt(user_request)
    messages = [
        SystemMessage(content=DEFAULT_SYSTEM_MESSAGE),
        HumanMessage(content=prompt),
    ]
    try:
        response = await asyncio.wait_for(llm.ainvoke(messages), timeout=float(timeout_seconds))
        raw_text = _message_text(response)
        return parse_design_spec(raw_text)
    except WebsiteDesignValidationError as exc:
        raise WebsiteDesignGenerationError(f"The LLM design response failed validation: {exc}") from exc
    except asyncio.TimeoutError as exc:
        raise WebsiteDesignGenerationError(
            f"Website design generation exceeded the {timeout_seconds:g}-second timeout."
        ) from exc
    except WebsiteDesignGenerationError:
        raise
    except Exception as exc:
        # Avoid exposing provider response bodies, credentials, or request headers.
        raise WebsiteDesignGenerationError("The configured LLM provider failed to generate a website design.") from exc
