"""RunPod Serverless vLLM client using the Queue-based /run and /status API."""
from __future__ import annotations

import asyncio
import time
from typing import Any, Iterable

import httpx
from langchain_core.messages import AIMessage, BaseMessage
from backend.config.logger import logger
from backend.config.settings import settings


# Qwen3-4B is deployed with a 4,096-token context window. Reserve room for
# generated output and template overhead before submitting a paid RunPod job.
MODEL_CONTEXT_TOKENS = 4096
PROMPT_SAFETY_MARGIN_TOKENS = 256
DEFAULT_MAX_INPUT_TOKENS = 2800


def _estimate_tokens(text: str) -> int:
    """Conservative, dependency-free estimate; not an exact Qwen tokenizer."""
    import re

    pieces = re.findall(r"\w+|[^\w\s]", text, flags=re.UNICODE)
    lexical_estimate = len(pieces) * 1.35
    character_estimate = len(text) / 3.0
    non_ascii_count = sum(1 for char in text if ord(char) > 127)
    multilingual_estimate = non_ascii_count * 0.65
    return int(max(lexical_estimate, character_estimate, multilingual_estimate))


def _render_messages(messages: Iterable[BaseMessage]) -> str:
    parts = []
    for message in messages:
        role = getattr(message, "type", "human")
        role = {"human": "User", "ai": "Assistant", "system": "System"}.get(role, "User")
        content = message.content
        if not isinstance(content, str):
            content = str(content)
        if content.strip():
            parts.append(f"{role}:\\n{content.strip()}")
    parts.append("Assistant:\\n")
    return "\\n\\n".join(parts)


def _fit_prompt_to_context(messages: Iterable[BaseMessage], max_output_tokens: int) -> str:
    """Drop oldest chat turns first, then compact oversized message bodies.

    The newest user request and system instructions are retained. If one message
    alone is too large, its middle is omitted while preserving its beginning
    (instructions) and ending (often the actual transcript/question).
    """
    message_list = list(messages)
    input_budget = max(
        512,
        min(
            DEFAULT_MAX_INPUT_TOKENS,
            MODEL_CONTEXT_TOKENS - max_output_tokens - PROMPT_SAFETY_MARGIN_TOKENS,
        ),
    )

    prompt = _render_messages(message_list)
    estimate = _estimate_tokens(prompt)
    if estimate <= input_budget:
        return prompt

    # Remove older conversation turns, but never remove system messages or the
    # most recent user message.
    while estimate > input_budget:
        removable = next(
            (
                index for index, message in enumerate(message_list)
                if getattr(message, "type", "human") in {"human", "ai"}
                and not (
                    getattr(message, "type", "human") == "human"
                    and index == max(
                        (i for i, item in enumerate(message_list)
                         if getattr(item, "type", "human") == "human"),
                        default=-1,
                    )
                )
            ),
            None,
        )
        if removable is None:
            break
        message_list.pop(removable)
        prompt = _render_messages(message_list)
        estimate = _estimate_tokens(prompt)

    if estimate > input_budget:
        # Compact the largest body iteratively. Keep both its start and end.
        for _ in range(len(message_list) + 2):
            candidates = [
                (len(str(message.content)), index)
                for index, message in enumerate(message_list)
                if isinstance(message.content, str) and len(message.content) > 1200
            ]
            if not candidates:
                break
            _, index = max(candidates)
            message = message_list[index]
            content = str(message.content)
            current_estimate = _estimate_tokens(_render_messages(message_list))
            ratio = max(0.15, min(0.85, input_budget / max(current_estimate, 1) * 0.88))
            keep_chars = max(1000, int(len(content) * ratio))
            head = int(keep_chars * 0.72)
            tail = keep_chars - head
            compacted = (
                content[:head]
                + "\\n\\n[Middle of this message omitted to fit the model context window.]\\n\\n"
                + content[-tail:]
            )
            if getattr(message, "type", "human") == "human":
                message_list[index] = type(message)(content=compacted)
            elif getattr(message, "type", "human") == "system":
                message_list[index] = type(message)(content=compacted)
            else:
                message_list[index] = type(message)(content=compacted)
            prompt = _render_messages(message_list)
            estimate = _estimate_tokens(prompt)
            if estimate <= input_budget:
                break

    if estimate > input_budget:
        raise ValueError(
            "RunPod prompt is too large for the 4,096-token model context. "
            "The request was stopped before submission to avoid a paid failed job. "
            "Reduce the lesson/transcript size or split it into smaller sections."
        )

    logger.warning(
        "RunPod prompt compacted before submission | estimated_input_tokens=%s | budget=%s",
        estimate,
        input_budget,
    )
    return prompt


def _messages_to_prompt(messages: Iterable[BaseMessage]) -> str:
    """Compatibility wrapper; applies the configured model context budget."""
    return _fit_prompt_to_context(messages, max_output_tokens=1024)


def _extract_text(payload: Any) -> str:
    """Parse the vLLM text-completion response returned in RunPod output[]."""
    if isinstance(payload, str):
        return payload.strip()
    if isinstance(payload, dict):
        # RunPod wraps the worker response in output[], while some templates
        # return the vLLM response object directly.
        if isinstance(payload.get("output"), list):
            texts = []
            for item in payload["output"]:
                if isinstance(item, dict):
                    choices = item.get("choices") or []
                    if choices and isinstance(choices[0], dict):
                        texts.append(str(choices[0].get("text") or ""))
            return "".join(texts).strip()
        choices = payload.get("choices") or []
        if choices and isinstance(choices[0], dict):
            return str(choices[0].get("text") or "").strip()
        if isinstance(payload.get("text"), str):
            return payload["text"].strip()
    raise RuntimeError("RunPod response did not contain generated text.")


class RunPodLLM:
    """Async RunPod Serverless client with queue polling and LangChain interfaces."""

    def __init__(
        self,
        endpoint_id: str | None = None,
        api_key: str | None = None,
        timeout: float | None = None,
        poll_interval: float | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> None:
        # No-argument construction continues to use the original shared
        # chatbot + IndicTrans2 endpoint. Separate services may override it.
        self.endpoint_id = (settings.RUNPOD_ENDPOINT_ID if endpoint_id is None else endpoint_id).strip()
        self.api_key = (settings.RUNPOD_API_KEY if api_key is None else api_key).strip()
        self.timeout = float(settings.RUNPOD_TIMEOUT_SECONDS if timeout is None else timeout)
        selected_poll_interval = (
            settings.RUNPOD_POLL_INTERVAL_SECONDS if poll_interval is None else poll_interval
        )
        self.poll_interval = max(0.5, float(selected_poll_interval))
        selected_max_tokens = settings.RUNPOD_MAX_TOKENS if max_tokens is None else max_tokens
        self.max_tokens = min(1024, max(128, int(selected_max_tokens)))
        selected_temperature = settings.RUNPOD_TEMPERATURE if temperature is None else temperature
        self.temperature = float(selected_temperature)
        self.base_url = f"https://api.runpod.ai/v2/{self.endpoint_id}" if self.endpoint_id else ""

    @property
    def configured(self) -> bool:
        return bool(self.endpoint_id and self.api_key)

    async def ainvoke(self, messages: list[BaseMessage]) -> AIMessage:
        if not self.configured:
            raise RuntimeError("RunPod is not configured. Set RUNPOD_ENDPOINT_ID and RUNPOD_API_KEY.")

        prompt = _fit_prompt_to_context(messages, self.max_tokens)
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        # This matches the tested RunPod vLLM worker input format.
        payload = {
            "input": {
                "prompt": prompt,
                "temperature": self.temperature,
                "max_tokens": self.max_tokens,
            }
        }
        started = time.monotonic()
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout, connect=20.0),
            headers=headers,
        ) as client:
            submit = await client.post(f"{self.base_url}/run", json=payload)
            submit.raise_for_status()
            job = submit.json()
            job_id = job.get("id")
            if not job_id:
                raise RuntimeError(f"RunPod did not return a job ID: {str(job)[:500]}")

            logger.info("RunPod job submitted | job_id=%s | model=Qwen3-4B", job_id)
            deadline = started + self.timeout
            while time.monotonic() < deadline:
                await asyncio.sleep(self.poll_interval)
                status_response = await client.get(f"{self.base_url}/status/{job_id}")
                status_response.raise_for_status()
                result = status_response.json()
                status = str(result.get("status", "")).upper()

                if status == "COMPLETED":
                    text = _extract_text(result)
                    if not text:
                        raise RuntimeError("RunPod completed the job but returned empty text.")
                    logger.info(
                        "RunPod inference completed | job_id=%s | elapsed=%.2fs",
                        job_id, time.monotonic() - started,
                    )
                    return AIMessage(content=text)
                if status in {"FAILED", "CANCELLED", "TIMED_OUT"}:
                    raise RuntimeError(
                        f"RunPod job {status.lower()}: {str(result.get('error') or result)[:1000]}"
                    )
                if status not in {"IN_QUEUE", "IN_PROGRESS"}:
                    logger.debug("RunPod job status | job_id=%s | status=%s", job_id, status)

        raise TimeoutError(f"RunPod inference exceeded {self.timeout:.0f} seconds.")

    async def astream(self, messages: list[BaseMessage]):
        """Compatibility stream: queue endpoint returns completed output, not token events."""
        response = await self.ainvoke(messages)
        # Preserve existing astream consumer interface. This is buffered, not
        # true token streaming; use a dedicated vLLM streaming endpoint for that.
        yield response
