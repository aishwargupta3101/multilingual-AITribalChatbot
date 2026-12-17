"""
Phase 9.8.3 controlled RunPod IndicTrans2 runtime audit.

Safety:
- No requests are sent unless --run-live is supplied.
- RunPod credentials are read from the existing application settings object.
- Credentials and endpoint IDs are never printed or written to the report.
- The RunPod probe is instantiated WITHOUT a local fallback, so a successful
  result proves the RunPod path itself returned text.
- Local fallback testing is a separate, explicit option.
- This script does not change production services, routes, or language registry.

Run from project root:
    python scripts/run_phase9_8_3_audit.py --run-live
Optional:
    python scripts/run_phase9_8_3_audit.py --run-live --pairs english:hindi,hindi:english
    python scripts/run_phase9_8_3_audit.py --run-live --include-local-fallback
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DEFAULT_PAIRS = [
    ("english", "hindi"),
    ("hindi", "english"),
    ("english", "bengali"),
    ("english", "tamil"),
]

# Short, neutral, non-sensitive probe sentences. These test service response,
# not translation quality or dialect coverage.
PROBE_TEXT = {
    ("english", "hindi"): "Good morning. How are you today?",
    ("hindi", "english"): "सुप्रभात। आज आप कैसे हैं?",
    ("english", "bengali"): "Good morning. How are you today?",
    ("english", "tamil"): "Good morning. How are you today?",
}

def _load_runtime():
    try:
        from backend.config.settings import settings
        from backend.translation.runpod_indictrans_client import RunPodIndicTransClient
    except Exception as exc:
        raise RuntimeError(
            "Could not import application settings or RunPod client. "
            "Check the module paths in this script against your current checkout."
        ) from exc
    return settings, RunPodIndicTransClient

def _safe_status(exc: Exception) -> tuple[str, str]:
    # Never serialize raw exception text; it may contain request details.
    name = type(exc).__name__.lower()
    if isinstance(exc, (TimeoutError, ConnectionError, OSError)):
        return "BLOCKED_TRANSIENT", type(exc).__name__
    if any(token in name for token in ("timeout", "url", "connection")):
        return "BLOCKED_TRANSIENT", type(exc).__name__
    return "PARTIAL", type(exc).__name__

def _parse_pairs(raw: str | None):
    if not raw:
        return DEFAULT_PAIRS
    pairs = []
    for item in raw.split(","):
        parts = item.strip().lower().replace("-", "_").split(":")
        if len(parts) != 2 or not all(parts):
            raise ValueError(f"Invalid pair '{item}'. Use source:target.")
        pairs.append((parts[0], parts[1]))
    if len(pairs) > 8:
        raise ValueError("Maximum 8 pairs per controlled run.")
    return pairs

def run_probe(
    provider: str,
    translate: Callable[[str, str, str], str],
    pairs: list[tuple[str, str]],
) -> list[dict]:
    results = []
    for source, target in pairs:
        sample = PROBE_TEXT.get((source, target), "This is a short translation test.")
        started = time.perf_counter()
        try:
            output = translate(sample, source, target)
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            if not isinstance(output, str) or not output.strip():
                status, detail = "NOT_WORKING", "EMPTY_OR_NON_TEXT_OUTPUT"
                output_chars = 0
            else:
                status, detail = "WORKING", "NON_EMPTY_OUTPUT_ONLY_QUALITY_NOT_VERIFIED"
                output_chars = len(output.strip())
            results.append({
                "provider": provider,
                "source_language": source,
                "target_language": target,
                "status": status,
                "latency_ms": elapsed_ms,
                "output_chars": output_chars,
                "detail": detail,
            })
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            status, detail = _safe_status(exc)
            results.append({
                "provider": provider,
                "source_language": source,
                "target_language": target,
                "status": status,
                "latency_ms": elapsed_ms,
                "output_chars": 0,
                "detail": detail,
            })
    return results

def write_reports(results: list[dict], out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    json_path = out_dir / f"phase9_8_3_runtime_audit_{stamp}.json"
    csv_path = out_dir / f"phase9_8_3_runtime_audit_{stamp}.csv"
    payload = {
        "phase": "9.8.3",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "note": "WORKING means non-empty output only; translation quality requires human review.",
        "results": results,
    }
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "provider", "source_language", "target_language", "status",
                "latency_ms", "output_chars", "detail",
            ],
        )
        writer.writeheader()
        writer.writerows(results)
    return json_path, csv_path

def main():
    parser = argparse.ArgumentParser(description="Controlled Phase 9.8.3 runtime audit")
    parser.add_argument("--run-live", action="store_true", help="Actually submit live RunPod requests.")
    parser.add_argument("--pairs", help="Comma-separated source:target pairs; max 8.")
    parser.add_argument("--include-local-fallback", action="store_true",
                        help="Separately test local IndicTrans2 on the same pairs.")
    parser.add_argument("--output-dir", default="reports/language_capability_audit")
    args = parser.parse_args()

    pairs = _parse_pairs(args.pairs)
    if not args.run_live:
        print("DRY RUN: no network requests were sent.")
        print("Pairs selected:", ", ".join(f"{a}->{b}" for a, b in pairs))
        print("Re-run with --run-live to submit the controlled RunPod probes.")
        return 0

    settings, RunPodIndicTransClient = _load_runtime()
    endpoint_id = getattr(settings, "RUNPOD_TRANSLATION_ENDPOINT_ID", None)
    api_key = getattr(settings, "RUNPOD_TRANSLATION_API_KEY", None)
    if not endpoint_id or not api_key:
        print("BLOCKED: RunPod endpoint configuration is missing. Values were not displayed.")
        return 2

    timeout_seconds = getattr(settings, "RUNPOD_TIMEOUT_SECONDS", 600)
    poll_interval_seconds = getattr(settings, "RUNPOD_POLL_INTERVAL_SECONDS", 2)
    results = []

    # Deliberately omit fallback_service: this isolates the RunPod result.
    runpod_client = RunPodIndicTransClient(
        endpoint_id=endpoint_id,
        api_key=api_key,
        timeout_seconds=timeout_seconds,
        poll_interval_seconds=poll_interval_seconds,
        fallback_service=None,
    )
    results.extend(run_probe("runpod_indictrans2", runpod_client.translate, pairs))

    if args.include_local_fallback:
        try:
            from backend.translation.indictrans_service_lru_cache import indictrans_service
            results.extend(run_probe("local_indictrans2_fallback", indictrans_service.translate, pairs))
        except Exception as exc:
            results.append({
                "provider": "local_indictrans2_fallback",
                "source_language": "",
                "target_language": "",
                "status": "PARTIAL",
                "latency_ms": 0,
                "output_chars": 0,
                "detail": f"IMPORT_OR_INITIALIZATION_{type(exc).__name__}",
            })

    json_path, csv_path = write_reports(results, Path(args.output_dir))
    print("\nPhase 9.8.3 results")
    for row in results:
        print(
            f"{row['provider']} | {row['source_language']}->{row['target_language']} "
            f"| {row['status']} | {row['latency_ms']} ms | {row['detail']}"
        )
    print(f"\nJSON report: {json_path}")
    print(f"CSV report:  {csv_path}")
    print("No credentials, endpoint IDs, raw outputs, or exception messages were saved.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
