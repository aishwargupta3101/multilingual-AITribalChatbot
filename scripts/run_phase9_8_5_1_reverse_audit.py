"""Run Phase 9.8.5.1 using saved Phase 9.8.5 forward outputs."""
from __future__ import annotations

import argparse
from pathlib import Path

from backend.services.phase9_8_5_1_reverse_audit import (
    load_forward_outputs, run_reverse_probes, summarize_results, write_reports,
)


def build_clients():
    # Credentials are read from application settings and are never printed or written.
    from backend.config.settings import settings
    from backend.translation.runpod_indictrans_client import RunPodIndicTransClient
    from backend.translation.indictrans_service_lru_cache import indictrans_service

    clients = {"local_indictrans2": indictrans_service}
    endpoint_id = getattr(settings, "RUNPOD_TRANSLATION_ENDPOINT_ID", None)
    api_key = getattr(settings, "RUNPOD_TRANSLATION_API_KEY", None)
    if endpoint_id and api_key:
        clients["runpod_indictrans2"] = RunPodIndicTransClient(
            endpoint_id=endpoint_id,
            api_key=api_key,
            timeout_seconds=getattr(settings, "RUNPOD_TRANSLATION_TIMEOUT_SECONDS", 600),
            poll_interval_seconds=getattr(settings, "RUNPOD_TRANSLATION_POLL_INTERVAL_SECONDS", 2),
            fallback_service=None,
        )
    return clients


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Path to the Phase 9.8.5 JSON report.")
    parser.add_argument("--output-dir", default="reports/language_capability_audit")
    parser.add_argument("--run-live", action="store_true", help="Send reverse translation requests.")
    args = parser.parse_args()

    forward_rows = load_forward_outputs(args.input)
    print(f"Loaded {len(forward_rows)} saved successful forward outputs.")
    print("No new forward requests will be sent.")
    if not args.run_live:
        print("DRY RUN: no provider requests were sent. Add --run-live to execute reverse probes.")
        return

    clients = build_clients()
    results = run_reverse_probes(forward_rows, clients)
    json_path, csv_path = write_reports(results, args.output_dir)
    print("Reverse audit summary:")
    for provider, counts in summarize_results(results).items():
        print(f"  {provider}: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    print(f"JSON: {json_path}")
    print(f"CSV:  {csv_path}")
    print("WORKING means non-empty output only; human translation quality is not validated.")


if __name__ == "__main__":
    main()
