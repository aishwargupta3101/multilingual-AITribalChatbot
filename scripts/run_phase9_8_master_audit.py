"""Consolidated Phase 9.8 audit runner.

Combines generic-language capability probes with human-reference quality evaluation.
Dry-run is the default. Live requests require --run-live.
Does not modify production services, registry, routes, frontend, Tai Khamti RAG, or Gondi.
"""
from __future__ import annotations

import argparse
import ast
import csv
import importlib.util
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

EXCLUDED = {"english", "tai_khamti", "gondi"}
TRANSIENT = {"TimeoutError", "URLError", "ConnectionError", "HTTPError",
             "OSError", "ReadTimeout", "ConnectTimeout"}
MAX_LANGUAGES = 30
MAX_REPEATS = 5
MAX_REFERENCE_ROWS_PER_BATCH = 40

def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load existing audit module: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def load_registry(registry_file: str | None = None):
    candidates = [Path(registry_file).expanduser()] if registry_file else sorted(
        (ROOT / "backend").rglob("supported_languages.py"))
    path = next((p.resolve() for p in candidates if p.is_file()), None)
    if path is None:
        raise FileNotFoundError("supported_languages.py not found; use --registry-file.")
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "SUPPORTED_LANGUAGES" for t in node.targets
        ):
            value = ast.literal_eval(node.value)
            if not isinstance(value, dict):
                raise ValueError("SUPPORTED_LANGUAGES must be a dictionary.")
            return value, path
    raise ValueError(f"SUPPORTED_LANGUAGES literal not found in {path}")

def eligible_languages(registry, requested=None):
    eligible = {
        k: v for k, v in registry.items()
        if isinstance(v, dict) and v.get("translation_status") == "supported"
        and v.get("indictrans_code") and k not in EXCLUDED
    }
    if requested:
        keys = [x.strip().lower() for x in requested.split(",") if x.strip()]
        unknown = sorted(set(keys) - set(eligible))
        if unknown:
            raise ValueError("Languages not eligible for generic IndicTrans audit: " + ", ".join(unknown))
        eligible = {k: eligible[k] for k in keys}
    if not eligible:
        raise ValueError("No eligible generic IndicTrans languages found.")
    if len(eligible) > MAX_LANGUAGES:
        raise ValueError(f"Safety limit is {MAX_LANGUAGES} languages; found {len(eligible)}.")
    return eligible

def load_reference_rows(path: Path):
    required = {"language_code", "language_name", "context_id", "context_category",
                "english_source", "reference_translation", "reviewer", "review_status"}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError("Reference CSV missing columns: " + ", ".join(sorted(missing)))
        rows = [{k: (v or "").strip() for k, v in row.items() if k} for row in reader]
    issues = []
    seen = set()
    for line, row in enumerate(rows, start=2):
        code, context = row.get("language_code", ""), row.get("context_id", "")
        key = (code, context)
        if not code or not context:
            issues.append(f"Row {line}: language_code and context_id are required.")
        if key in seen:
            issues.append(f"Row {line}: duplicate language_code/context_id pair: {code}/{context}.")
        seen.add(key)
        for field in ("language_name", "context_category", "english_source"):
            if not row.get(field, ""):
                issues.append(f"Row {line}: {field} is required.")
        status = row.get("review_status", "pending").lower()
        if status not in {"pending", "approved", "rejected"}:
            issues.append(f"Row {line}: invalid review_status.")
        if status == "rejected":
            issues.append(f"Row {line}: reference is marked rejected.")
    if issues:
        raise ValueError("Reference CSV validation failed:\n" + "\n".join(issues[:60]))
    approved = [r for r in rows if r.get("review_status", "").lower() == "approved"
                and r.get("reference_translation", "") and r.get("reviewer", "")]
    return rows, approved, []

def build_directional_rows(approved_rows):
    output = []
    for row in approved_rows:
        code = row["language_code"].strip()
        english = row["english_source"].strip()
        translated = row["reference_translation"].strip()
        if not (code and english and translated and row.get("reviewer", "").strip()):
            continue
        output.append({"source_language": "english", "target_language": code,
                       "source_text": english, "reference_translation": translated})
        output.append({"source_language": code, "target_language": "english",
                       "source_text": translated, "reference_translation": english})
    return output

def build_clients():
    from backend.config.settings import settings
    from backend.translation.indictrans_service_lru_cache import indictrans_service
    from backend.translation.runpod_indictrans_client import RunPodIndicTransClient
    clients = {"local_indictrans2": indictrans_service.translate}
    endpoint = getattr(settings, "RUNPOD_TRANSLATION_ENDPOINT_ID", None)
    key = getattr(settings, "RUNPOD_TRANSLATION_API_KEY", None)
    if endpoint and key:
        clients["runpod_indictrans2"] = RunPodIndicTransClient(
            endpoint_id=endpoint, api_key=key,
            timeout_seconds=getattr(settings, "RUNPOD_TIMEOUT_SECONDS", 600),
            poll_interval_seconds=getattr(settings, "RUNPOD_POLL_INTERVAL_SECONDS", 2),
            fallback_service=None,
        ).translate
    return clients, bool(endpoint and key)

def _probe(translate, provider, language, display_name, source_text, repeats):
    results = []
    forward_outputs = []
    for source, target, text_in in [("english", language, source_text)]:
        samples, errors = [], []
        for repeat in range(1, repeats + 1):
            start = time.perf_counter()
            try:
                output = translate(text_in, source, target)
                latency = round((time.perf_counter() - start) * 1000, 2)
                if isinstance(output, str) and output.strip():
                    clean = output.strip()
                    samples.append({"repeat": repeat, "latency_ms": latency, "output": clean})
                    forward_outputs.append(clean)
                else:
                    errors.append({"repeat": repeat, "latency_ms": latency, "error_type": "EMPTY_OUTPUT"})
            except Exception as exc:
                errors.append({"repeat": repeat,
                               "latency_ms": round((time.perf_counter() - start) * 1000, 2),
                               "error_type": type(exc).__name__})
        results.append(_probe_record(provider, language, display_name, source, target, repeats, samples, errors))
    # Reverse each successful forward output independently. This avoids the
    # earlier reverse-audit bug where reverse probes had no forward input.
    for index, forward in enumerate(forward_outputs, start=1):
        start = time.perf_counter()
        try:
            output = translate(forward, language, "english")
            latency = round((time.perf_counter() - start) * 1000, 2)
            samples = ([{"repeat": index, "latency_ms": latency, "output": output.strip()}]
                       if isinstance(output, str) and output.strip() else [])
            errors = [] if samples else [{"repeat": index, "latency_ms": latency, "error_type": "EMPTY_OUTPUT"}]
        except Exception as exc:
            samples = []
            errors = [{"repeat": index,
                       "latency_ms": round((time.perf_counter() - start) * 1000, 2),
                       "error_type": type(exc).__name__}]
        results.append(_probe_record(provider, language, display_name, language, "english",
                                     1, samples, errors))
    if not forward_outputs:
        results.append(_probe_record(provider, language, display_name, language, "english",
                                     repeats, [], [{"repeat": i, "error_type": "NO_FORWARD_OUTPUT"}
                                                   for i in range(1, repeats + 1)]))
    return results

def _probe_record(provider, language, display_name, source, target, attempts, samples, errors):
    status = "WORKING" if len(samples) == attempts else (
        "PARTIAL" if samples or any(e.get("error_type") not in TRANSIENT for e in errors)
        else "BLOCKED_TRANSIENT" if errors else "NOT_WORKING")
    lat = [s["latency_ms"] for s in samples]
    return {
        "provider": provider, "language": language, "language_name": display_name,
        "source_language": source, "target_language": target, "status": status,
        "success_count": len(samples), "attempt_count": attempts,
        "latency_median_ms": round(statistics.median(lat), 2) if lat else None,
        "latency_min_ms": min(lat) if lat else None, "latency_max_ms": max(lat) if lat else None,
        "outputs": samples, "errors": errors,
    }

def evaluate_references(rows, clients, repeats, evaluator):
    out = []
    for idx, row in enumerate(rows, start=1):
        for provider, translate in clients.items():
            samples, errors = [], []
            for repeat in range(1, repeats + 1):
                start = time.perf_counter()
                try:
                    hypothesis = translate(row["source_text"], row["source_language"], row["target_language"])
                    latency = round((time.perf_counter() - start) * 1000, 2)
                    if not isinstance(hypothesis, str) or not hypothesis.strip():
                        errors.append({"repeat": repeat, "latency_ms": latency, "error_type": "EMPTY_OUTPUT"})
                        continue
                    metrics = evaluator.evaluate_pair(row["reference_translation"], hypothesis.strip())
                    samples.append({"repeat": repeat, "latency_ms": latency,
                                     "output": hypothesis.strip(), **metrics})
                except Exception as exc:
                    errors.append({"repeat": repeat,
                                   "latency_ms": round((time.perf_counter() - start) * 1000, 2),
                                   "error_type": type(exc).__name__})
            lat = [x["latency_ms"] for x in samples]
            out.append({
                "row": idx, "provider": provider,
                "source_language": row["source_language"], "target_language": row["target_language"],
                "source_text": row["source_text"], "reference_translation": row["reference_translation"],
                "status": "WORKING" if samples else ("BLOCKED_OR_FAILED" if errors else "NOT_WORKING"),
                "success_count": len(samples), "attempt_count": repeats,
                "latency_median_ms": round(statistics.median(lat), 2) if lat else None,
                "latency_min_ms": min(lat) if lat else None, "latency_max_ms": max(lat) if lat else None,
                "bleu_mean": round(statistics.mean(x["bleu_sentence"] for x in samples), 2) if samples else None,
                "chrf_mean": round(statistics.mean(x["chrf_sentence"] for x in samples), 2) if samples else None,
                "outputs": samples, "errors": errors,
                "quality_note": "Single-reference BLEU/chrF-style metrics are screening signals, not human approval."
            })
    return out

def write_outputs(payload, outdir):
    outdir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    jp, cp, mp = (outdir / f"phase9_8_master_audit_{stamp}.{ext}" for ext in ("json", "csv", "md"))
    jp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    rows = []
    for section in ("capability_results", "quality_results"):
        for item in payload.get(section, []):
            row = dict(item)
            row["audit_section"] = section
            row["outputs"] = json.dumps(row.get("outputs", []), ensure_ascii=False)
            row["errors"] = json.dumps(row.get("errors", []), ensure_ascii=False)
            rows.append(row)
    cols = sorted({k for r in rows for k in r})
    with cp.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["audit_section"] + [c for c in cols if c != "audit_section"],
                                extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    lines = [
        "# Phase 9.8 Master Audit",
        f"- Created (UTC): {payload['created_at_utc']}",
        f"- Eligible generic languages: {len(payload['inventory'])}",
        f"- Approved human references: {payload['approved_reference_count']}",
        f"- Quality rows: {len(payload['quality_results'])}",
        "",
        "## Scope and safeguards",
        "- Capability responses mean non-empty output, not translation quality.",
        "- Quality metrics are screening signals; fluent human review remains required.",
        "- Tai Khamti RAG and Gondi are excluded; no production registry changes are made.",
        "",
        "## Capability summary",
    ]
    for provider, counts in payload.get("capability_summary", {}).items():
        lines.append(f"- **{provider}:** " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    lines += ["", "## Quality summary"]
    for provider, items in payload.get("quality_summary", {}).items():
        valid = [x for x in items if x.get("bleu_mean") is not None]
        lines.append(f"- **{provider}:** {len(valid)} evaluated rows; "
                     f"mean BLEU={round(statistics.mean(x['bleu_mean'] for x in valid), 2) if valid else 'N/A'}; "
                     f"mean chrF={round(statistics.mean(x['chrf_mean'] for x in valid), 2) if valid else 'N/A'}")
    lines += ["", "## Interpretation", "Do not remove languages based only on this report. Investigate transient failures, "
              "review outputs with fluent speakers, and consider latency cache effects."]
    mp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return jp, cp, mp

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Phase 9.8.6 CSV; pending rows allowed for capability-only audit.")
    parser.add_argument("--registry-file", default="")
    parser.add_argument("--languages", default="", help="Optional comma-separated language keys.")
    parser.add_argument("--source-text", default="Good morning. How are you today?")
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--run-live", action="store_true")
    parser.add_argument("--output-dir", default="reports/language_capability_audit")
    args = parser.parse_args(argv)
    if not 1 <= args.repeats <= MAX_REPEATS:
        raise SystemExit(f"--repeats must be 1..{MAX_REPEATS}")
    if not args.source_text.strip():
        raise SystemExit("--source-text cannot be blank")
    registry, registry_path = load_registry(args.registry_file or None)
    selected = eligible_languages(registry, args.languages)
    all_rows, approved, validation_issues = load_reference_rows(Path(args.input))
    directional = build_directional_rows(approved)
    # Existing Phase 9.8.4 evaluator enforces 40 rows/run. The master runner
    # uses its metric functions but chunks reference rows safely.
    batches = [directional[i:i + MAX_REFERENCE_ROWS_PER_BATCH]
               for i in range(0, len(directional), MAX_REFERENCE_ROWS_PER_BATCH)]
    inventory = [{"language": k, "name": v.get("name", k),
                  "indictrans_code_present": bool(v.get("indictrans_code"))} for k, v in selected.items()]
    print(f"Registry: {registry_path}")
    print(f"Eligible languages: {len(selected)}; capability requests per provider up to {len(selected)*3*args.repeats}")
    print(f"Reference rows: {len(all_rows)}; approved: {len(approved)}; directional quality rows: {len(directional)}")
    print(f"Quality evaluation batches: {len(batches)} (max {MAX_REFERENCE_ROWS_PER_BATCH} rows each)")
    print("Excluded: English, Tai Khamti dedicated RAG, and Gondi.")
    if not args.run_live:
        print("DRY RUN: no provider requests sent. Add --run-live to execute.")
        return 0
    evaluator = _load_module("phase9_8_4_evaluator", ROOT / "scripts" / "run_phase9_8_4_evaluation.py")
    clients, runpod_ready = build_clients()
    cap_results = []
    for key, val in selected.items():
        for provider, translate in clients.items():
            cap_results.extend(_probe(translate, provider, key, val.get("name", key),
                                      args.source_text, args.repeats))
        if not runpod_ready:
            for source, target in (("english", key), (key, "english")):
                cap_results.append(_probe_record("runpod_indictrans2", key, val.get("name", key),
                    source, target, args.repeats, [], [{"error_type": "SKIPPED_NOT_CONFIGURED"}]))
    quality_results = []
    if approved:
        # Preserve row limit by processing chunks; combine outputs in one report.
        for batch in batches:
            quality_results.extend(evaluate_references(batch, clients, args.repeats, evaluator))
    else:
        print("No approved human references: quality scoring skipped; capability probes will still run.")
    cap_summary = {}
    for provider in sorted({r["provider"] for r in cap_results}):
        counts = {}
        for r in cap_results:
            if r["provider"] == provider:
                counts[r["status"]] = counts.get(r["status"], 0) + 1
        cap_summary[provider] = counts
    quality_summary = {p: [r for r in quality_results if r["provider"] == p]
                       for p in sorted({r["provider"] for r in quality_results})}
    payload = {
        "phase": "9.8 master audit",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "inventory": inventory,
        "input_rows": len(all_rows),
        "approved_reference_count": len(approved),
        "pending_or_unapproved_count": len(all_rows) - len(approved),
        "validation_issue_count": len(validation_issues),
        "capability_results": cap_results,
        "capability_summary": cap_summary,
        "quality_results": quality_results,
        "quality_summary": quality_summary,
        "safeguards": ["No production code or registry changes", "Tai Khamti RAG excluded",
                       "Gondi excluded", "RunPod has no local fallback",
                       "Quality metrics require human interpretation"],
    }
    jp, cp, mp = write_outputs(payload, Path(args.output_dir))
    print("\nCapability summary:")
    for provider, counts in cap_summary.items():
        print(f"  {provider}: {counts}")
    print(f"JSON: {jp}\nCSV: {cp}\nMarkdown: {mp}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
