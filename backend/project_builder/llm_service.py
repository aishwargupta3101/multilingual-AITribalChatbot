"""Groq-backed AI service for the Tribal AI website builder.

This module intentionally isolates website-builder planning from the chatbot's
local Llama/Qwen services. The chatbot uses its own backend.llm.llama_service
module and is not affected by this provider configuration.
"""
from __future__ import annotations

import os
from typing import Any

import httpx


GROQ_API_BASE = os.getenv(
    "GROQ_API_BASE", "https://api.groq.com/openai/v1"
).strip().rstrip("/")

# Prefer a website-builder-specific model, then the project's existing Groq
# model settings. This works with the current .env without extra changes.
LLM_MODEL = (
    os.getenv("WEBSITE_BUILDER_GROQ_MODEL", "").strip()
    or os.getenv("GROQ_MODEL", "").strip()
    or os.getenv("GROQ_WEBSITE_MODEL", "").strip()
    or "openai/gpt-oss-120b"
)

LLM_TIMEOUT = float(
    os.getenv("WEBSITE_BUILDER_LLM_TIMEOUT")
    or os.getenv("GROQ_WEBSITE_TIMEOUT")
    or "120"
)

# Backwards-compatible alias for any diagnostics importing the old name.
LLM_BASE_URL = GROQ_API_BASE


def _groq_api_key() -> str:
    """Return the configured Groq API key without ever logging it."""
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "GROQ_API_KEY is missing. Add it to the backend environment."
        )
    return key


def _response_error_detail(response: httpx.Response) -> str:
    """Extract a safe, bounded provider error description."""
    try:
        body: Any = response.json()
        if isinstance(body, dict):
            error = body.get("error", body)
            if isinstance(error, dict):
                detail = error.get("message") or error.get("error") or str(error)
            else:
                detail = str(error)
        else:
            detail = str(body)
    except (ValueError, TypeError):
        detail = response.text
    return " ".join(str(detail).split())[:1200] or "No error details returned."


async def generate_response(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.3,
    max_tokens: int = 3000,
) -> str:
    """Generate a response using Groq's OpenAI-compatible Chat Completions API.

    The website blueprint prompt requests JSON, so JSON-object mode is enabled.
    The function retains the old generate_response signature to avoid changes to
    ai_planner.py and its existing call sites.
    """
    api_key = _groq_api_key()
    if not LLM_MODEL:
        raise RuntimeError("No Groq model is configured for the website builder.")
    if not isinstance(system_prompt, str) or not system_prompt.strip():
        raise ValueError("The website planner system prompt is empty.")
    if not isinstance(user_prompt, str) or not user_prompt.strip():
        raise ValueError("The website planner user prompt is empty.")

    messages = [
        {"role": "system", "content": system_prompt.strip()},
        {"role": "user", "content": user_prompt.strip()},
    ]
    payload: dict[str, Any] = {
        "model": LLM_MODEL,
        "messages": messages,
        "temperature": max(0.0, min(float(temperature), 2.0)),
        "max_completion_tokens": max(256, int(max_tokens)),
        "stream": False,
        "response_format": {"type": "json_object"},
    }

    # GPT-OSS models support these controls on Groq. Keep them conditional so
    # changing to another Groq model does not send unsupported model arguments.
    if LLM_MODEL.startswith("openai/gpt-oss-"):
        payload["reasoning_effort"] = os.getenv(
            "WEBSITE_BUILDER_REASONING_EFFORT", "low"
        ).strip() or "low"
        payload["reasoning_format"] = "hidden"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    endpoint = f"{GROQ_API_BASE}/chat/completions"

    try:
        timeout = httpx.Timeout(LLM_TIMEOUT)
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(endpoint, headers=headers, json=payload)

        if response.is_error:
            detail = _response_error_detail(response)
            if response.status_code == 401:
                raise RuntimeError(
                    "Groq rejected the website-builder API key (HTTP 401). "
                    "Check GROQ_API_KEY in the API container environment."
                )
            if response.status_code == 429:
                raise RuntimeError(
                    "Groq rate limit reached while creating the website blueprint "
                    f"(HTTP 429): {detail}"
                )
            raise RuntimeError(
                f"Groq website-planning request failed (HTTP {response.status_code}): "
                f"{detail}"
            )

        try:
            result = response.json()
        except (ValueError, TypeError) as exc:
            raise RuntimeError("Groq returned a response that was not valid JSON.") from exc

        choices = result.get("choices") if isinstance(result, dict) else None
        if not isinstance(choices, list) or not choices:
            raise RuntimeError("Groq response contained no completion choices.")

        choice = choices[0] if isinstance(choices[0], dict) else {}
        message = choice.get("message") or {}
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return content.strip()

        finish_reason = choice.get("finish_reason", "unknown")
        refusal = message.get("refusal")
        if refusal:
            raise RuntimeError(f"Groq declined the blueprint request: {str(refusal)[:500]}")
        if finish_reason == "length":
            raise RuntimeError(
                "Groq reached the blueprint output-token limit. Increase "
                "max_tokens or shorten the technology catalog sent to the model."
            )
        raise RuntimeError(
            "Groq returned an empty blueprint response "
            f"(finish_reason={finish_reason})."
        )

    except httpx.TimeoutException as exc:
        raise RuntimeError(
            f"Groq website planning timed out after {LLM_TIMEOUT:g} seconds."
        ) from exc
    except httpx.RequestError as exc:
        raise RuntimeError(
            f"Could not connect to Groq at {GROQ_API_BASE}: {type(exc).__name__}."
        ) from exc
