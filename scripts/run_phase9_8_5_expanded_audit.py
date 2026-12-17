"""
Phase 9.8.5 – Expanded language capability audit.

Opt-in, read-only audit. It does not modify production code, registry, routes,
TTS, Tai Khamti RAG, Gondi integration, or frontend.

It tests English -> each generic IndicTrans language and the reverse direction
using the first translation as reverse input. This is a capability/reliability
probe, NOT a translation-quality benchmark. Human-reviewed reference datasets
are still required for quality decisions.
"""
from __future__ import annotations

import argparse
import csv
import ast
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_TEXT = "Good morning. How are you today?"
MAX_LANGUAGES = 30
MAX_REPEATS = 3
TRANSIENT_ERRORS = {
    "TimeoutError", "URLError", "ConnectionError", "HTTPError",
    "OSError", "ReadTimeout", "ConnectTimeout",
}

def load_registry(registry_file: str | None = None):
    """Read the registry literal with AST; never import/execute its module."""
    candidates = []
    if registry_file:
        candidates.append(Path(registry_file).expanduser())
    else:
        candidates.extend(sorted((ROOT / "backend").rglob("supported_languages.py")))
    registry_path = next((p.resolve() for p in candidates if p.is_file()), None)
    if registry_path is None:
        raise FileNotFoundError(
            "Could not locate supported_languages.py under backend. "
            "Pass --registry-file with its exact path."
        )
    tree = ast.parse(registry_path.read_text(encoding="utf-8"), filename=str(registry_path))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "SUPPORTED_LANGUAGES"
            for target in node.targets
        ):
            registry = ast.literal_eval(node.value)
            if not isinstance(registry, dict):
                raise RuntimeError("SUPPORTED_LANGUAGES must be a dictionary.")
            print(f"Loaded language registry safely from: {registry_path}")
            return registry
    raise RuntimeError(f"SUPPORTED_LANGUAGES literal not found in {registry_path}.")

def classify(statuses, error_types):
    if statuses and not error_types:
        return "WORKING"
    if statuses:
        return "PARTIAL"
    if error_types and all(e in TRANSIENT_ERRORS for e in error_types):
        return "BLOCKED_TRANSIENT"
    if error_types:
        return "PARTIAL"
    return "NOT_WORKING"

def build_clients():
    from backend.config.settings import settings
    from backend.translation.runpod_indictrans_client import RunPodIndicTransClient
    from backend.translation.indictrans_service_lru_cache import indictrans_service

    endpoint = getattr(settings, "RUNPOD_TRANSLATION_ENDPOINT_ID", None)
    key = getattr(settings, "RUNPOD_TRANSLATION_API_KEY", None)
    clients = {"local_indictrans2": indictrans_service.translate}
    if endpoint and key:
        clients["runpod_indictrans2"] = RunPodIndicTransClient(
            endpoint_id=endpoint,
            api_key=key,
            timeout_seconds=getattr(settings, "RUNPOD_TIMEOUT_SECONDS", 600),
            poll_interval_seconds=getattr(settings, "RUNPOD_POLL_INTERVAL_SECONDS", 2),
            fallback_service=None,
        ).translate
    else:
        print("RunPod not configured: RunPod provider will be marked SKIPPED.")
    return clients, bool(endpoint and key)

def run_probe(language, display_name, translate, provider, repeats, source_text):
    directions = [
        ("english", language, source_text),
        (language, "english", None),
    ]
    pair_results = []
    for source, target, fixed_text in directions:
        samples, errors = [], []
        reverse_input = None
        for repeat in range(1, repeats + 1):
            text_in = fixed_text if fixed_text is not None else reverse_input
            if not text_in:
                errors.append({"repeat": repeat, "error_type": "NO_FORWARD_OUTPUT"})
                continue
            started = time.perf_counter()
            try:
                output = translate(text_in, source, target)
                elapsed = round((time.perf_counter() - started) * 1000, 2)
                if not isinstance(output, str) or not output.strip():
                    errors.append({"repeat": repeat, "latency_ms": elapsed, "error_type": "EMPTY_OUTPUT"})
                    continue
                output = output.strip()
                samples.append({"repeat": repeat, "latency_ms": elapsed, "output": output})
                if source == "english":
                    reverse_input = output
            except Exception as exc:
                elapsed = round((time.perf_counter() - started) * 1000, 2)
                errors.append({
                    "repeat": repeat,
                    "latency_ms": elapsed,
                    "error_type": type(exc).__name__,
                })
        latencies = [x["latency_ms"] for x in samples]
        status = "WORKING" if len(samples) == repeats else (
            "PARTIAL" if samples or any(
                e.get("error_type") not in TRANSIENT_ERRORS for e in errors
            ) else (
                "BLOCKED_TRANSIENT" if errors else "NOT_WORKING"
            )
        )
        pair_results.append({
            "provider": provider,
            "language": language,
            "language_name": display_name,
            "source_language": source,
            "target_language": target,
            "status": status,
            "success_count": len(samples),
            "attempt_count": repeats,
            "latency_median_ms": sorted(latencies)[len(latencies)//2] if latencies else None,
            "latency_min_ms": min(latencies) if latencies else None,
            "latency_max_ms": max(latencies) if latencies else None,
            "outputs": samples,
            "errors": errors,
        })
    return pair_results

def write_reports(results, inventory, outdir):
    outdir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    json_path = outdir / f"phase9_8_5_expanded_audit_{stamp}.json"
    csv_path = outdir / f"phase9_8_5_expanded_audit_{stamp}.csv"
    payload = {
        "phase": "9.8.5",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "purpose": "Capability and reliability probe; not human translation-quality approval.",
        "inventory": inventory,
        "results": results,
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    columns = [
        "provider", "language", "language_name", "source_language", "target_language",
        "status", "success_count", "attempt_count", "latency_median_ms",
        "latency_min_ms", "latency_max_ms", "outputs", "errors",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for item in results:
            row = dict(item)
            row["outputs"] = json.dumps(item["outputs"], ensure_ascii=False)
            row["errors"] = json.dumps(item["errors"], ensure_ascii=False)
            writer.writerow(row)
    return json_path, csv_path

def main():
    parser = argparse.ArgumentParser(description="Phase 9.8.5 expanded language audit")
    parser.add_argument("--registry-file", default="", help="Exact path to supported_languages.py; auto-discovered under backend by default.")
    parser.add_argument("--languages", default="", help="Comma-separated registry keys; default: all generic supported languages.")
    parser.add_argument("--source-text", default=DEFAULT_TEXT)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--run-live", action="store_true", help="Send live translation requests.")
    parser.add_argument("--output-dir", default="reports/language_capability_audit")
    args = parser.parse_args()
    if not 1 <= args.repeats <= MAX_REPEATS:
        raise SystemExit(f"--repeats must be 1..{MAX_REPEATS}")
    if not args.source_text.strip():
        raise SystemExit("--source-text cannot be blank")

    registry = load_registry(args.registry_file or None)
    generic = {
        key: value for key, value in registry.items()
        if value.get("translation_status") == "supported"
        and value.get("indictrans_code")
        and key not in {"english", "tai_khamti", "gondi"}
    }
    if args.languages.strip():
        requested = [x.strip().lower() for x in args.languages.split(",") if x.strip()]
        unknown = sorted(set(requested) - set(generic))
        if unknown:
            raise SystemExit("Not eligible for generic IndicTrans audit: " + ", ".join(unknown))
        selected = {k: generic[k] for k in requested}
    else:
        selected = generic
    if not selected:
        raise SystemExit("No eligible generic translation languages found.")
    if len(selected) > MAX_LANGUAGES:
        raise SystemExit(f"Registry has {len(selected)} eligible languages; safety limit is {MAX_LANGUAGES}.")

    inventory = []
    for key, value in selected.items():
        inventory.append({
            "language": key,
            "name": value.get("name", key),
            "indictrans_code_present": bool(value.get("indictrans_code")),
            "registry_status": value.get("translation_status"),
            "audit_scope": "generic_indictrans",
        })
    print(f"Eligible languages: {len(selected)}; directional probes per provider: {len(selected)*2}; repeats={args.repeats}")
    print("Excluded by design: experimental languages, Tai Khamti dedicated RAG, and Gondi.")
    if not args.run_live:
        print("DRY RUN: no provider requests were sent.")
        print("Review the inventory, then rerun with --run-live.")
        for item in inventory:
            print(f"- {item['language']}: {item['name']}")
        return 0

    clients, runpod_ready = build_clients()
    results = []
    for key, value in selected.items():
        for provider, translate in clients.items():
            results.extend(run_probe(
                key, value.get("name", key), translate, provider,
                args.repeats, args.source_text,
            ))
        if not runpod_ready:
            for source, target in (("english", key), (key, "english")):
                results.append({
                    "provider": "runpod_indictrans2", "language": key,
                    "language_name": value.get("name", key),
                    "source_language": source, "target_language": target,
                    "status": "SKIPPED_NOT_CONFIGURED", "success_count": 0,
                    "attempt_count": args.repeats, "latency_median_ms": None,
                    "latency_min_ms": None, "latency_max_ms": None,
                    "outputs": [], "errors": [],
                })
    json_path, csv_path = write_reports(results, inventory, Path(args.output_dir))
    print("\nStatus summary")
    for provider in ("runpod_indictrans2", "local_indictrans2"):
        subset = [r for r in results if r["provider"] == provider]
        counts = {}
        for row in subset:
            counts[row["status"]] = counts.get(row["status"], 0) + 1
        print(f"{provider}: {counts}")
    print(f"JSON report: {json_path}")
    print(f"CSV report:  {csv_path}")
    print("Non-empty output means capability response only; fluent human review is required for quality.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
