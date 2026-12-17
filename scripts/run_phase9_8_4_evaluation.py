"""
Phase 9.8.4 – repeatable translation quality and latency evaluation.

This is an opt-in audit utility. It does not alter production services/routes.
Live provider requests occur only with --run-live. RunPod is instantiated
without local fallback so provider measurements remain separate.

Reference CSV columns:
    source_language,target_language,source_text,reference_translation

Use human-reviewed references. One row per test sentence. Keep the dataset
small initially; max 40 rows, max 5 repetitions.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

REQUIRED_COLUMNS = {
    "source_language", "target_language", "source_text", "reference_translation"
}
MAX_ROWS = 40
MAX_REPEATS = 5


def load_reference_csv(path: Path):
    if not path.exists():
        raise FileNotFoundError(f"Reference CSV not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = set(reader.fieldnames or [])
        missing = REQUIRED_COLUMNS - columns
        if missing:
            raise ValueError("Reference CSV missing columns: " + ", ".join(sorted(missing)))
        rows = []
        for line, row in enumerate(reader, start=2):
            source = (row.get("source_text") or "").strip()
            reference = (row.get("reference_translation") or "").strip()
            src_lang = (row.get("source_language") or "").strip().lower()
            tgt_lang = (row.get("target_language") or "").strip().lower()
            if not all((source, reference, src_lang, tgt_lang)):
                raise ValueError(f"Blank required value at CSV line {line}")
            rows.append({
                "source_language": src_lang,
                "target_language": tgt_lang,
                "source_text": source,
                "reference_translation": reference,
            })
            if len(rows) > MAX_ROWS:
                raise ValueError(f"Maximum {MAX_ROWS} reference rows per run")
    if not rows:
        raise ValueError("Reference CSV contains no test rows")
    return rows


def _tokens(text):
    # Unicode-aware tokenization; retains native-script letter/number runs.
    return re.findall(r"[^\W_]+", text.casefold(), flags=re.UNICODE)


def _ngrams(tokens, n):
    return Counter(tuple(tokens[i:i+n]) for i in range(max(0, len(tokens)-n+1)))


def sentence_bleu(reference: str, hypothesis: str, max_n: int = 4) -> float:
    """Small dependency-free smoothed sentence BLEU, returned on 0–100 scale."""
    ref, hyp = _tokens(reference), _tokens(hypothesis)
    if not hyp:
        return 0.0
    precisions = []
    for n in range(1, max_n + 1):
        h_counts = _ngrams(hyp, n)
        r_counts = _ngrams(ref, n)
        total = sum(h_counts.values())
        if total == 0:
            continue
        clipped = sum(min(count, r_counts[gram]) for gram, count in h_counts.items())
        precisions.append((clipped + 1.0) / (total + 1.0))
    if not precisions:
        return 0.0
    brevity = 1.0 if len(hyp) > len(ref) else math.exp(1 - len(ref) / max(1, len(hyp)))
    return round(100.0 * brevity * math.exp(sum(math.log(p) for p in precisions) / len(precisions)), 2)


def sentence_chrf(reference: str, hypothesis: str, max_n: int = 6, beta: float = 2.0) -> float:
    """Character n-gram F-score (chrF-style), returned on 0–100 scale."""
    ref = re.sub(r"\s+", " ", reference.strip())
    hyp = re.sub(r"\s+", " ", hypothesis.strip())
    if not ref or not hyp:
        return 0.0
    scores = []
    for n in range(1, max_n + 1):
        rc = Counter(ref[i:i+n] for i in range(max(0, len(ref)-n+1)))
        hc = Counter(hyp[i:i+n] for i in range(max(0, len(hyp)-n+1)))
        overlap = sum(min(v, rc[k]) for k, v in hc.items())
        hp = overlap / max(1, sum(hc.values()))
        rp = overlap / max(1, sum(rc.values()))
        if hp + rp == 0:
            scores.append(0.0)
        else:
            b2 = beta * beta
            scores.append((1+b2)*hp*rp/(b2*hp+rp))
    return round(100.0 * sum(scores) / len(scores), 2)


def evaluate_pair(reference: str, hypothesis: str):
    return {
        "bleu_sentence": sentence_bleu(reference, hypothesis),
        "chrf_sentence": sentence_chrf(reference, hypothesis),
    }


def _build_clients():
    from backend.config.settings import settings
    from backend.translation.runpod_indictrans_client import RunPodIndicTransClient
    from backend.translation.indictrans_service_lru_cache import indictrans_service

    endpoint_id = getattr(settings, "RUNPOD_TRANSLATION_ENDPOINT_ID", None)
    api_key = getattr(settings, "RUNPOD_TRANSLATION_API_KEY", None)
    if not endpoint_id or not api_key:
        raise RuntimeError("RunPod configuration missing; values were not displayed.")

    runpod = RunPodIndicTransClient(
        endpoint_id=endpoint_id,
        api_key=api_key,
        timeout_seconds=getattr(settings, "RUNPOD_TIMEOUT_SECONDS", 600),
        poll_interval_seconds=getattr(settings, "RUNPOD_POLL_INTERVAL_SECONDS", 2),
        fallback_service=None,
    )
    return {
        "runpod_indictrans2": runpod.translate,
        "local_indictrans2": indictrans_service.translate,
    }


def run_evaluation(rows, clients, repeats):
    results = []
    for row_index, row in enumerate(rows, start=1):
        for provider, translate in clients.items():
            samples = []
            errors = []
            for repeat in range(1, repeats + 1):
                started = time.perf_counter()
                try:
                    output = translate(
                        row["source_text"],
                        row["source_language"],
                        row["target_language"],
                    )
                    latency = round((time.perf_counter() - started) * 1000, 2)
                    if not isinstance(output, str) or not output.strip():
                        errors.append("EMPTY_OUTPUT")
                        continue
                    metrics = evaluate_pair(row["reference_translation"], output.strip())
                    samples.append({
                        "repeat": repeat,
                        "latency_ms": latency,
                        "output": output.strip(),
                        **metrics,
                    })
                except Exception as exc:
                    latency = round((time.perf_counter() - started) * 1000, 2)
                    # Exception messages are omitted to avoid leaking endpoint details.
                    errors.append({
                        "repeat": repeat,
                        "latency_ms": latency,
                        "error_type": type(exc).__name__,
                    })
            latencies = [x["latency_ms"] for x in samples]
            bleu = [x["bleu_sentence"] for x in samples]
            chrf = [x["chrf_sentence"] for x in samples]
            results.append({
                "row": row_index,
                "provider": provider,
                "source_language": row["source_language"],
                "target_language": row["target_language"],
                "source_text": row["source_text"],
                "reference_translation": row["reference_translation"],
                "status": "WORKING" if samples else ("BLOCKED_OR_FAILED" if errors else "NOT_WORKING"),
                "success_count": len(samples),
                "attempt_count": repeats,
                "latency_median_ms": round(sorted(latencies)[len(latencies)//2], 2) if latencies else None,
                "latency_min_ms": min(latencies) if latencies else None,
                "latency_max_ms": max(latencies) if latencies else None,
                "bleu_mean": round(sum(bleu)/len(bleu), 2) if bleu else None,
                "chrf_mean": round(sum(chrf)/len(chrf), 2) if chrf else None,
                "outputs": samples,
                "errors": errors,
                "quality_note": "Automatic single-reference metrics are screening signals, not human quality approval.",
            })
    return results


def write_reports(results, output_dir: Path):
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    json_path = output_dir / f"phase9_8_4_quality_latency_{stamp}.json"
    csv_path = output_dir / f"phase9_8_4_quality_latency_{stamp}.csv"
    payload = {
        "phase": "9.8.4",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "metric_note": "Sentence BLEU and chrF-style scores are screening metrics; human review is required.",
        "results": results,
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    columns = [
        "row", "provider", "source_language", "target_language", "status",
        "success_count", "attempt_count", "latency_median_ms", "latency_min_ms",
        "latency_max_ms", "bleu_mean", "chrf_mean", "source_text",
        "reference_translation", "outputs", "errors", "quality_note",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for item in results:
            row = dict(item)
            row["outputs"] = json.dumps(item["outputs"], ensure_ascii=False)
            row["errors"] = json.dumps(item["errors"], ensure_ascii=False)
            writer.writerow(row)
    return json_path, csv_path


def main():
    parser = argparse.ArgumentParser(description="Phase 9.8.4 translation quality and latency audit")
    parser.add_argument("--reference-csv", default="data/phase9_8_4_reference_translations.csv")
    parser.add_argument("--run-live", action="store_true", help="Submit live translation requests.")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output-dir", default="reports/language_capability_audit")
    args = parser.parse_args()
    if not 1 <= args.repeats <= MAX_REPEATS:
        raise SystemExit(f"--repeats must be between 1 and {MAX_REPEATS}.")
    try:
        rows = load_reference_csv(Path(args.reference_csv))
    except Exception as exc:
        raise SystemExit(f"Reference dataset error: {exc}") from exc
    print(f"Loaded {len(rows)} human-reference rows; repeats={args.repeats}.")
    if not args.run_live:
        print("DRY RUN: no provider requests were sent.")
        print("Run with --run-live after reviewing the reference CSV.")
        return 0
    clients = _build_clients()
    results = run_evaluation(rows, clients, args.repeats)
    json_path, csv_path = write_reports(results, Path(args.output_dir))
    print("\nProvider summary")
    for provider in clients:
        subset = [r for r in results if r["provider"] == provider]
        successes = sum(r["success_count"] for r in subset)
        attempts = sum(r["attempt_count"] for r in subset)
        print(f"{provider}: {successes}/{attempts} successful attempts")
    print(f"JSON report: {json_path}")
    print(f"CSV report:  {csv_path}")
    print("Review outputs with a language-competent reviewer before classifying quality.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
