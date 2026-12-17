"""Safe, opt-in runtime probes for translation providers.

This module does not read .env, make network calls, load models, or modify
production services. Callers must explicitly inject a translation function.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from typing import Callable, Optional


@dataclass
class ProbeResult:
    provider: str
    source_language: str
    target_language: str
    status: str
    latency_ms: Optional[float] = None
    output_chars: int = 0
    detail: str = ""


def configuration_status(endpoint_id: str | None, api_key: str | None) -> dict:
    """Report presence only; never return or log credential values."""
    endpoint_present = bool(str(endpoint_id or "").strip())
    key_present = bool(str(api_key or "").strip())
    return {
        "endpoint_configured": endpoint_present,
        "api_key_configured": key_present,
        "ready_for_runpod_probe": endpoint_present and key_present,
    }


def run_translation_probe(
    *,
    provider: str,
    translate: Callable[[str, str, str], str],
    text: str,
    source_language: str,
    target_language: str,
) -> ProbeResult:
    """Run one explicitly requested probe using an injected provider callable."""
    if not callable(translate):
        raise TypeError("translate must be callable")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Probe text must be a non-empty string")

    started = time.perf_counter()
    try:
        output = translate(text.strip(), source_language, target_language)
        elapsed = (time.perf_counter() - started) * 1000
        if not isinstance(output, str) or not output.strip():
            return ProbeResult(
                provider, source_language, target_language,
                "NOT_WORKING", round(elapsed, 2), 0,
                "Provider returned empty or non-text output.",
            )
        return ProbeResult(
            provider, source_language, target_language,
            "WORKING", round(elapsed, 2), len(output.strip()),
            "Non-empty translation returned. Translation quality requires human review.",
        )
    except TimeoutError as exc:
        status = "BLOCKED_TRANSIENT"
        detail = f"Timeout: {type(exc).__name__}"
    except (ConnectionError, OSError) as exc:
        status = "BLOCKED_TRANSIENT"
        detail = f"Provider/network unavailable: {type(exc).__name__}"
    except Exception as exc:
        # Do not include exception text: it may contain request details or secrets.
        status = "PARTIAL"
        detail = f"Provider raised {type(exc).__name__}; inspect protected logs."

    elapsed = (time.perf_counter() - started) * 1000
    return ProbeResult(
        provider, source_language, target_language, status,
        round(elapsed, 2), 0, detail,
    )


def result_to_dict(result: ProbeResult) -> dict:
    """Convert a probe result to a JSON-serializable dictionary."""
    return asdict(result)
