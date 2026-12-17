"""Non-invasive language capability audit helpers.

This module reports configured routes separately from verified runtime support.
It deliberately does not import model/provider services or make network calls.
"""
from __future__ import annotations

from typing import Any, Mapping, Iterable


def build_language_capability_matrix(
    supported_languages: Mapping[str, Mapping[str, Any]],
    translation_supported: Iterable[str],
    tts_language_codes: Mapping[str, str],
    chat_language_vector_dbs: Mapping[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Build a static configuration matrix; no row is marked runtime-working."""
    translation_supported = set(translation_supported)
    tts_language_codes = dict(tts_language_codes)
    chat_language_vector_dbs = dict(chat_language_vector_dbs or {})

    rows = []
    for code, metadata in supported_languages.items():
        declared_status = str(metadata.get("translation_status", "unspecified"))
        is_tai_khamti = code == "tai_khamti" or declared_status == "dedicated_rag"

        if is_tai_khamti:
            translation_route = "dedicated_rag_not_generic_translation"
            chat_route = "dedicated_tai_khamti_rag"
        elif code in translation_supported:
            translation_route = "configured_generic_translation"
            chat_route = "general_chat_with_translation"
        else:
            translation_route = "not_in_translation_service_allowlist"
            chat_route = "general_chat_translation_unverified_or_unavailable"

        tts_route = (
            "configured:" + tts_language_codes[code]
            if code in tts_language_codes
            else "not_configured"
        )

        rows.append({
            "language": code,
            "display_name": str(metadata.get("name", code)),
            "registry_status": declared_status,
            "chat_route": chat_route,
            "translation_route": translation_route,
            "tts_route": tts_route,
            "vector_db_configured": code in chat_language_vector_dbs,
            "runtime_chat_status": "NOT_TESTED",
            "runtime_translation_status": "NOT_TESTED",
            "runtime_tts_status": "NOT_TESTED",
            "overall_status": "CONFIGURED_UNVERIFIED",
            "notes": (
                "Tai Khamti uses its dedicated RAG path; do not test it through generic translation."
                if is_tai_khamti else
                "Configuration only; runtime provider availability and output quality are not established."
            ),
        })
    return rows


def classify_probe_result(
    *,
    succeeded: bool,
    error_kind: str | None = None,
    output_text: str | None = None,
) -> str:
    """Classify an individual live probe without confusing outages with unsupported languages.

    error_kind values:
      unsupported_language, provider_unavailable, timeout, rate_limited,
      model_not_loaded, empty_output, invalid_output, unknown
    """
    if succeeded and isinstance(output_text, str) and output_text.strip():
        return "WORKING"
    if error_kind in {"provider_unavailable", "timeout", "rate_limited", "model_not_loaded"}:
        return "BLOCKED_TRANSIENT"
    if error_kind in {"unsupported_language", "empty_output", "invalid_output"}:
        return "NOT_WORKING"
    return "PARTIAL"


def summarize_probe_statuses(statuses: Iterable[str]) -> str:
    """Combine independent checks into Working / Partial / Not Working / Blocked."""
    values = [str(value).upper() for value in statuses]
    if not values:
        return "NOT_TESTED"
    if all(value == "WORKING" for value in values):
        return "WORKING"
    if all(value == "BLOCKED_TRANSIENT" for value in values):
        return "BLOCKED_TRANSIENT"
    if all(value == "NOT_WORKING" for value in values):
        return "NOT_WORKING"
    if any(value == "WORKING" for value in values):
        return "PARTIAL"
    if any(value == "BLOCKED_TRANSIENT" for value in values):
        return "BLOCKED_TRANSIENT"
    return "NOT_WORKING"


def render_markdown_report(rows: list[dict[str, Any]]) -> str:
    """Render a concise static audit report without implying live validation."""
    columns = [
        ("Language", "language"),
        ("Registry", "registry_status"),
        ("Chat route", "chat_route"),
        ("Translation route", "translation_route"),
        ("TTS route", "tts_route"),
        ("Runtime", "overall_status"),
    ]
    lines = [
        "# Phase 9.8 – Language Capability Audit",
        "",
        "**Scope:** static configuration inspection only. No live provider inference was performed.",
        "",
        "| " + " | ".join(label for label, _ in columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for row in rows:
        values = [str(row[key]).replace("|", r"\|") for _, key in columns]
        lines.append("| " + " | ".join(values) + " |")
    lines.extend([
        "",
        "## Interpretation",
        "",
        "- `CONFIGURED_UNVERIFIED` means a code/configuration route exists; it does not mean a live request succeeded.",
        "- `NOT_TESTED` means runtime chat, translation, and speech probes remain outstanding.",
        "- Provider timeouts, rate limits, missing credentials, and unavailable model endpoints must be reported as blocked/transient, not as unsupported languages.",
        "- Do not remove or hide a language based only on this static report.",
        "- Tai Khamti remains on its dedicated RAG path and is excluded from generic translation probes.",
        "- Gondi is listed only as registry metadata; this audit does not invoke or modify Gondi integration.",
        "",
    ])
    return "\n".join(lines)
