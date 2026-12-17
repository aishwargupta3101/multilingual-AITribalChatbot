"""Offline translation-quality evaluation and capability reporting.

This module never runs translation inference. It scores candidate translations
against human-reviewed references supplied in a JSONL dataset.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

from backend.translation.supported_languages import (
    SUPPORTED_LANGUAGES,
    GENERIC_TRANSLATION_LANGUAGES,
)

ALIASES = {
    "en": "english", "eng": "english", "eng_latn": "english",
    "hi": "hindi", "hin": "hindi", "hin_deva": "hindi",
    "mni": "manipuri", "mni_beng": "manipuri", "manipuri_beng": "manipuri",
    "manipuri_bengali": "manipuri",
    "mni_mtei": "manipuri_mtei", "manipuri_mayek": "manipuri_mtei",
    "kas_deva": "kashmiri_deva", "snd_deva": "sindhi_deva",
}


def normalize_language(value: str) -> str:
    key = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    return ALIASES.get(key, key)


def translation_pair_capability(source_language: str, target_language: str) -> dict[str, Any]:
    """Describe configured route availability, never assert measured quality."""
    source = normalize_language(source_language)
    target = normalize_language(target_language)

    if source not in SUPPORTED_LANGUAGES or target not in SUPPORTED_LANGUAGES:
        status = "unsupported"
        reason = "One or both language codes are absent from the central registry."
    elif source == target:
        status = "no_translation_needed"
        reason = "Source and target languages are identical."
    elif source in GENERIC_TRANSLATION_LANGUAGES and target in GENERIC_TRANSLATION_LANGUAGES:
        if "manipuri_mtei" in {source, target} or "manipuri" in {source, target}:
            status = "special_route_configured"
            reason = "A dedicated Manipuri/Meitei Mayek route is configured; quality is not yet validated."
        else:
            status = "generic_route_configured"
            reason = "The generic translation route is configured; this does not establish translation quality."
    else:
        status = "not_enabled"
        reason = "The language is experimental or reserved for a dedicated non-translation pipeline."

    return {
        "source_language": source,
        "target_language": target,
        "status": status,
        "quality_validated": False,
        "reason": reason,
    }


def _tokens(text: str) -> list[str]:
    return re.findall(r"\w+|[^\w\s]", str(text).lower(), flags=re.UNICODE)


def _ngrams(tokens: list[str], n: int) -> Counter:
    return Counter(tuple(tokens[i:i+n]) for i in range(max(0, len(tokens)-n+1)))


def sentence_bleu(candidate: str, reference: str, max_order: int = 4) -> float:
    """Smoothed sentence BLEU in [0, 1], implemented without external packages."""
    cand = _tokens(candidate)
    ref = _tokens(reference)
    if not cand:
        return 1.0 if not ref else 0.0
    if not ref:
        return 0.0
    precisions = []
    for n in range(1, max_order + 1):
        cand_ngrams = _ngrams(cand, n)
        ref_ngrams = _ngrams(ref, n)
        total = sum(cand_ngrams.values())
        if total == 0:
            continue
        clipped = sum(min(count, ref_ngrams[gram]) for gram, count in cand_ngrams.items())
        precisions.append((clipped + 1.0) / (total + 1.0))
    if not precisions:
        return 0.0
    brevity_penalty = 1.0 if len(cand) > len(ref) else math.exp(1.0 - len(ref) / len(cand))
    return brevity_penalty * math.exp(sum(math.log(p) for p in precisions) / len(precisions))


def chrf(candidate: str, reference: str, max_order: int = 6, beta: float = 2.0) -> float:
    """Character n-gram F-beta score in [0, 1], whitespace-normalized."""
    cand = re.sub(r"\s+", " ", str(candidate).strip())
    ref = re.sub(r"\s+", " ", str(reference).strip())
    if not cand or not ref:
        return 1.0 if cand == ref else 0.0
    scores = []
    for n in range(1, max_order + 1):
        c = Counter(cand[i:i+n] for i in range(max(0, len(cand)-n+1)))
        r = Counter(ref[i:i+n] for i in range(max(0, len(ref)-n+1)))
        c_total, r_total = sum(c.values()), sum(r.values())
        if not c_total or not r_total:
            continue
        overlap = sum(min(v, r[k]) for k, v in c.items())
        precision = overlap / c_total
        recall = overlap / r_total
        denom = beta * beta * precision + recall
        scores.append((1 + beta * beta) * precision * recall / denom if denom else 0.0)
    return sum(scores) / len(scores) if scores else 0.0


_REQUIRED = {
    "source_language", "target_language", "source_text",
    "reference_translation", "candidate_translation", "review_status",
}


def evaluate_records(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Score only human-reviewed records; report per-pair and overall metrics."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    rejected = 0
    for index, record in enumerate(records, start=1):
        missing = _REQUIRED - set(record)
        if missing:
            raise ValueError(f"Record {index} is missing fields: {', '.join(sorted(missing))}")
        if str(record["review_status"]).strip().lower() not in {"reviewed", "human_reviewed", "approved"}:
            rejected += 1
            continue
        if not str(record["reference_translation"]).strip() or not str(record["candidate_translation"]).strip():
            raise ValueError(f"Record {index} has an empty reference or candidate translation.")
        pair = (
            normalize_language(record["source_language"]),
            normalize_language(record["target_language"]),
        )
        groups[pair].append(record)

    pair_results = []
    all_bleu, all_chrf = [], []
    for (source, target), items in sorted(groups.items()):
        bleu_scores = [sentence_bleu(x["candidate_translation"], x["reference_translation"]) for x in items]
        chrf_scores = [chrf(x["candidate_translation"], x["reference_translation"]) for x in items]
        all_bleu.extend(bleu_scores)
        all_chrf.extend(chrf_scores)
        pair_results.append({
            "source_language": source,
            "target_language": target,
            "reviewed_examples": len(items),
            "average_sentence_bleu": round(sum(bleu_scores) / len(bleu_scores), 4),
            "average_chrf": round(sum(chrf_scores) / len(chrf_scores), 4),
            "capability": translation_pair_capability(source, target),
        })

    return {
        "metric_note": "BLEU and chrF are automatic similarity indicators, not a substitute for expert linguistic review.",
        "reviewed_examples": len(all_bleu),
        "skipped_unreviewed_examples": rejected,
        "average_sentence_bleu": round(sum(all_bleu) / len(all_bleu), 4) if all_bleu else None,
        "average_chrf": round(sum(all_chrf) / len(all_chrf), 4) if all_chrf else None,
        "language_pairs": pair_results,
    }


def evaluate_jsonl(path: str | Path) -> dict[str, Any]:
    records = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number}: {exc}") from exc
    return evaluate_records(records)
