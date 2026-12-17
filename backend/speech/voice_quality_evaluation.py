"""Offline evaluation helpers for multilingual STT, TTS and voice conversations.

This module does not call models or alter live speech services. It scores supplied
reference transcripts and human-reviewed audio evaluation records only.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any


def _normalise(text: str) -> list[str]:
    text = (text or "").casefold().strip()
    return re.findall(r"\w+", text, flags=re.UNICODE)


def _edit_distance(a: list[str], b: list[str]) -> int:
    previous = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        current = [i]
        for j, right in enumerate(b, 1):
            current.append(min(
                current[-1] + 1,
                previous[j] + 1,
                previous[j - 1] + (left != right),
            ))
        previous = current
    return previous[-1]


def error_rates(reference: str, hypothesis: str) -> dict[str, float]:
    """Return WER and CER as percentages; empty reference is not scoreable."""
    ref_words, hyp_words = _normalise(reference), _normalise(hypothesis)
    ref_chars = list("".join(ref_words))
    hyp_chars = list("".join(hyp_words))
    if not ref_words or not ref_chars:
        raise ValueError("Reference transcript must contain at least one letter or word.")
    return {
        "wer": 100.0 * _edit_distance(ref_words, hyp_words) / len(ref_words),
        "cer": 100.0 * _edit_distance(ref_chars, hyp_chars) / len(ref_chars),
    }


def evaluate_stt(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Score records containing language, reference, hypothesis and optional latency_ms."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for index, record in enumerate(records):
        language = str(record.get("language", "")).strip().lower()
        if not language:
            raise ValueError(f"STT record {index} is missing language.")
        scores = error_rates(str(record.get("reference", "")), str(record.get("hypothesis", "")))
        latency = record.get("latency_ms")
        if latency is not None and float(latency) < 0:
            raise ValueError(f"STT record {index} has negative latency_ms.")
        grouped[language].append({
            **scores,
            "latency_ms": float(latency) if latency is not None else None,
        })

    languages = {}
    for language, rows in sorted(grouped.items()):
        latencies = [row["latency_ms"] for row in rows if row["latency_ms"] is not None]
        languages[language] = {
            "samples": len(rows),
            "wer_percent": round(sum(r["wer"] for r in rows) / len(rows), 2),
            "cer_percent": round(sum(r["cer"] for r in rows) / len(rows), 2),
            "average_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
        }
    return {"evaluation": "stt", "languages": languages, "sample_count": len(records)}


def evaluate_tts(records: list[dict[str, Any]], minimum_reviewed_samples: int = 30) -> dict[str, Any]:
    """Summarise human-reviewed TTS records (ratings are integers from 1 to 5).

    Required per record: language, generated, intelligibility, pronunciation,
    naturalness, script_match, reviewer. A language is eligible for review status
    only when it has enough reviewed samples and all four mean ratings >= 4.
    """
    if minimum_reviewed_samples < 1:
        raise ValueError("minimum_reviewed_samples must be at least 1.")
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for index, record in enumerate(records):
        language = str(record.get("language", "")).strip().lower()
        if not language:
            raise ValueError(f"TTS record {index} is missing language.")
        if not record.get("generated"):
            grouped[language].append({"generated": False, "reviewed": False})
            continue
        reviewer = str(record.get("reviewer", "")).strip()
        dimensions = ("intelligibility", "pronunciation", "naturalness", "script_match")
        if not reviewer or any(record.get(key) is None for key in dimensions):
            grouped[language].append({"generated": True, "reviewed": False})
            continue
        ratings = {}
        for key in dimensions:
            value = float(record[key])
            if not 1 <= value <= 5:
                raise ValueError(f"TTS record {index} rating {key} must be between 1 and 5.")
            ratings[key] = value
        grouped[language].append({"generated": True, "reviewed": True, **ratings})

    languages = {}
    for language, rows in sorted(grouped.items()):
        reviewed = [r for r in rows if r["reviewed"]]
        generated = sum(bool(r["generated"]) for r in rows)
        dimensions = ("intelligibility", "pronunciation", "naturalness", "script_match")
        means = {
            key: round(sum(r[key] for r in reviewed) / len(reviewed), 2) if reviewed else None
            for key in dimensions
        }
        eligible = (
            len(reviewed) >= minimum_reviewed_samples
            and all(value is not None and value >= 4.0 for value in means.values())
        )
        languages[language] = {
            "samples": len(rows),
            "generation_success_rate_percent": round(100 * generated / len(rows), 2),
            "reviewed_samples": len(reviewed),
            "mean_ratings": means,
            "quality_review_passed": eligible,
        }
    return {
        "evaluation": "tts",
        "minimum_reviewed_samples": minimum_reviewed_samples,
        "languages": languages,
        "sample_count": len(records),
        "note": "A pass is an evaluation threshold, not a guarantee of universal speech quality.",
    }


def evaluate_voice_conversations(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarise end-to-end voice runs with success flags and optional latency_ms."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for index, record in enumerate(records):
        language = str(record.get("language", "")).strip().lower()
        if not language:
            raise ValueError(f"Voice record {index} is missing language.")
        latency = record.get("latency_ms")
        if latency is not None and float(latency) < 0:
            raise ValueError(f"Voice record {index} has negative latency_ms.")
        grouped[language].append({
            "success": bool(record.get("success")),
            "latency_ms": float(latency) if latency is not None else None,
        })
    languages = {}
    for language, rows in sorted(grouped.items()):
        latencies = [r["latency_ms"] for r in rows if r["latency_ms"] is not None]
        languages[language] = {
            "runs": len(rows),
            "success_rate_percent": round(100 * sum(r["success"] for r in rows) / len(rows), 2),
            "average_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
        }
    return {"evaluation": "voice_conversation", "languages": languages, "run_count": len(records)}


def load_jsonl(path: str | Path) -> list[dict[str, Any]]:
    """Load JSON Lines evaluation records."""
    records = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number}: {exc}") from exc
            if not isinstance(value, dict):
                raise ValueError(f"Line {line_number} must contain a JSON object.")
            records.append(value)
    return records
