"""Education LLM client: RunPod primary, Gemini/OpenRouter/Ollama fallbacks.

Keeps the EducationGeminiClient.ainvoke(prompt) interface used by existing routers.
"""
import asyncio
import os
from typing import Any

import httpx
from langchain_core.messages import HumanMessage, SystemMessage
from backend.config.logger import logger
from backend.llm.runpod_client import RunPodLLM


class EducationGeminiClient:
    def __init__(self) -> None:
        self.runpod = RunPodLLM()
        self.gemini_api_key = os.getenv("EDUCATION_GEMINI_API_KEY", "").strip()
        self.gemini_model = os.getenv("EDUCATION_GEMINI_MODEL", "gemini-2.5-flash").strip()
        self.timeout = float(os.getenv("EDUCATION_GEMINI_TIMEOUT_SECONDS", "120"))
        self.openrouter_api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
        self.openrouter_model = os.getenv("EDUCATION_OPENROUTER_MODEL", "openrouter/free").strip()
        self.openrouter_url = os.getenv(
            "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1/chat/completions"
        ).strip()
        self.ollama_url = os.getenv(
            "EDUCATION_OLLAMA_URL", "http://127.0.0.1:11434/api/generate"
        ).strip()
        self.ollama_model = os.getenv("EDUCATION_OLLAMA_MODEL", "llama3:latest").strip()
        self.enable_ollama = os.getenv(
            "EDUCATION_ENABLE_OLLAMA_FALLBACK", "false"
        ).strip().lower() in {"1", "true", "yes", "on"}

    async def ainvoke(self, prompt: str) -> str:
        errors: list[str] = []
        if self.runpod.configured:
            try:
                response = await self.runpod.ainvoke([
                    SystemMessage(content="You are Tribal AI, a helpful educational assistant. Follow the user's instructions carefully."),
                    HumanMessage(content=prompt),
                ])
                return str(response.content).strip()
            except Exception as exc:
                errors.append(f"RunPod: {type(exc).__name__}: {exc}")
                logger.exception("Education RunPod inference failed; trying configured fallbacks.")

        if self.gemini_api_key:
            try:
                return await self._call_gemini(prompt)
            except Exception as exc:
                errors.append(f"Gemini: {type(exc).__name__}: {exc}")
                logger.warning("Education Gemini failed; trying OpenRouter fallback.")

        if self.openrouter_api_key:
            try:
                return await self._call_openrouter(prompt)
            except Exception as exc:
                errors.append(f"OpenRouter: {type(exc).__name__}: {exc}")
                logger.warning("Education OpenRouter failed; trying Ollama fallback.")

        if self.enable_ollama:
            try:
                return await self._call_ollama(prompt)
            except Exception as exc:
                errors.append(f"Ollama: {type(exc).__name__}: {exc}")
                logger.exception("Education Ollama fallback failed.")

        raise RuntimeError("All Education AI providers failed. " + " | ".join(errors))

    async def _call_gemini(self, prompt: str) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.gemini_model}:generateContent"
        payload: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": float(os.getenv("EDUCATION_GEMINI_TEMPERATURE", "0.3")),
                "maxOutputTokens": int(os.getenv("EDUCATION_GEMINI_MAX_TOKENS", "16384")),
            },
        }
        transient_statuses = {429, 500, 502, 503, 504}
        attempts = max(1, int(os.getenv("EDUCATION_GEMINI_MAX_ATTEMPTS", "4")))
        async with httpx.AsyncClient(timeout=httpx.Timeout(self.timeout, connect=20.0)) as client:
            for attempt in range(attempts):
                try:
                    response = await client.post(url, headers={"x-goog-api-key": self.gemini_api_key}, json=payload)
                except (httpx.TimeoutException, httpx.NetworkError) as exc:
                    if attempt == attempts - 1:
                        raise RuntimeError(f"Gemini network failure after {attempts} attempts: {exc}") from exc
                    await asyncio.sleep(min(2 ** attempt, 20))
                    continue
                if response.status_code in transient_statuses:
                    if attempt == attempts - 1:
                        raise RuntimeError(f"Gemini unavailable (HTTP {response.status_code}): {response.text[:700]}")
                    try:
                        wait = float(response.headers.get("retry-after", ""))
                    except (TypeError, ValueError):
                        wait = 2 ** attempt
                    await asyncio.sleep(min(max(wait, 1.0), 20.0))
                    continue
                response.raise_for_status()
                data = response.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    raise RuntimeError(f"Gemini returned no candidates: {(data.get('promptFeedback') or {}).get('blockReason', 'unknown')}")
                candidate = candidates[0]
                parts = (candidate.get("content") or {}).get("parts") or []
                text = "".join(p.get("text", "") for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str)).strip()
                if not text:
                    raise RuntimeError(f"Gemini returned no text (finish reason: {candidate.get('finishReason', 'unknown')}).")
                if candidate.get("finishReason") == "MAX_TOKENS":
                    raise RuntimeError("Gemini output was truncated by the token limit.")
                return text
        raise RuntimeError("Gemini failed after retries.")

    async def _call_openrouter(self, prompt: str) -> str:
        payload = {
            "model": self.openrouter_model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": float(os.getenv("EDUCATION_OPENROUTER_TEMPERATURE", "0.3")),
            "max_tokens": int(os.getenv("EDUCATION_OPENROUTER_MAX_TOKENS", "8192")),
        }
        headers = {
            "Authorization": f"Bearer {self.openrouter_api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": os.getenv("OPENROUTER_SITE_URL", "http://localhost"),
            "X-Title": os.getenv("OPENROUTER_APP_NAME", "Education Assistant"),
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(self.timeout, connect=20.0)) as client:
            response = await client.post(self.openrouter_url, headers=headers, json=payload)
            response.raise_for_status()
        choices = response.json().get("choices") or []
        content = (choices[0].get("message") or {}).get("content") if choices else ""
        if isinstance(content, list):
            content = "".join(item.get("text", "") for item in content if isinstance(item, dict))
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("OpenRouter returned an empty response.")
        return content.strip()

    async def _call_ollama(self, prompt: str) -> str:
        payload = {
            "model": self.ollama_model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": float(os.getenv("EDUCATION_OLLAMA_TEMPERATURE", "0.3")),
                "num_predict": int(os.getenv("EDUCATION_OLLAMA_NUM_PREDICT", "8192")),
            },
        }
        timeout = float(os.getenv("EDUCATION_OLLAMA_TIMEOUT_SECONDS", "300"))
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=10.0)) as client:
            response = await client.post(self.ollama_url, json=payload)
            response.raise_for_status()
        text = (response.json().get("response") or "").strip()
        if not text:
            raise RuntimeError("Ollama returned an empty response.")
        return text
