"""Helpers for the isolated Phase 9.8.5.1 reverse translation audit."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any, Callable


def load_forward_outputs(report_path: str | Path) -> list[dict[str, Any]]:
    """Load only successful English-to-language outputs from a Phase 9.8.5 JSON report."""
    path = Path(report_path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("phase") != "9.8.5":
        raise ValueError("Input JSON is not a Phase 9.8.5 audit report.")

    selected: list[dict[str, Any]] = []
    for result in payload.get("results", []):
        if result.get("source_language") != "english":
            continue
        if result.get("status") != "WORKING":
            continue
        provider = result.get("provider")
        language = result.get("language")
        for output in result.get("outputs", []):
            translated = output.get("output")
            if not isinstance(translated, str) or not translated.strip():
                continue
            selected.append({
                "provider": provider,
                "language": language,
                "language_name": result.get("language_name", language),
                "source_language": "english",
                "target_language": language,
                "forward_repeat": output.get("repeat"),
                "forward_output": translated.strip(),
            })
    if not selected:
        raise ValueError("No successful English-to-language outputs were found.")
    return selected


def classify_error(exc: BaseException) -> str:
    message = f"{type(exc).__name__}: {exc}".lower()
    transient_terms = (
        "timeout", "timed out", "connection", "network", "temporarily",
        "unavailable", "502", "503", "504", "rate limit", "429",
    )
    return "BLOCKED_TRANSIENT" if any(term in message for term in transient_terms) else "PARTIAL"


def run_reverse_probes(
    forward_rows: list[dict[str, Any]],
    clients: dict[str, Any],
) -> list[dict[str, Any]]:
    """Translate each saved forward output back to English using its original provider."""
    results: list[dict[str, Any]] = []
    for row in forward_rows:
        provider = row["provider"]
        client = clients.get(provider)
        base = {
            "provider": provider,
            "language": row["language"],
            "language_name": row["language_name"],
            "source_language": row["target_language"],
            "target_language": "english",
            "forward_repeat": row["forward_repeat"],
            "input_text": row["forward_output"],
        }
        if client is None:
            results.append({**base, "status": "SKIPPED_NOT_CONFIGURED",
                            "output": "", "latency_ms": None, "error_type": "PROVIDER_NOT_CONFIGURED"})
            continue
        import time
        started = time.perf_counter()
        try:
            translated = client.translate(
                row["forward_output"], row["target_language"], "english"
            )
            latency = round((time.perf_counter() - started) * 1000, 2)
            if not isinstance(translated, str) or not translated.strip():
                results.append({**base, "status": "NOT_WORKING", "output": "",
                                "latency_ms": latency, "error_type": "EMPTY_OR_NON_TEXT_OUTPUT"})
            else:
                results.append({**base, "status": "WORKING", "output": translated.strip(),
                                "latency_ms": latency, "error_type": ""})
        except Exception as exc:
            latency = round((time.perf_counter() - started) * 1000, 2)
            results.append({**base, "status": classify_error(exc), "output": "",
                            "latency_ms": latency, "error_type": type(exc).__name__})
    return results


def summarize_results(results: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    summary: dict[str, dict[str, int]] = {}
    for row in results:
        provider = row["provider"]
        summary.setdefault(provider, {})
        status = row["status"]
        summary[provider][status] = summary[provider].get(status, 0) + 1
    return summary


def write_reports(results: list[dict[str, Any]], output_dir: str | Path) -> tuple[Path, Path]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "phase9_8_5_1_reverse_audit.json"
    csv_path = out / "phase9_8_5_1_reverse_audit.csv"
    payload = {
        "phase": "9.8.5.1",
        "purpose": "Reverse translation capability and reliability probe; not human quality approval.",
        "result_count": len(results),
        "summary": summarize_results(results),
        "results": results,
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = [
        "provider", "language", "language_name", "source_language", "target_language",
        "forward_repeat", "status", "latency_ms", "error_type", "input_text", "output",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(results)
    return json_path, csv_path
