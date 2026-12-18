"""Heuristic implementation-coverage audit for generated website projects.

This is diagnostic only: source text matches are signals, not proof that a feature
works. The audit never executes generated code and never blocks project saving.
"""
from __future__ import annotations

import re
from typing import Any, Mapping

MAX_REQUIREMENTS = 24
MAX_SOURCE_CHARS = 2_000_000


def _normalise(value: Any) -> str:
    text = str(value or "")
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    text = text.casefold()
    return " ".join(re.findall(r"[a-z0-9]+", text))


def _requirements(blueprint: Mapping[str, Any]) -> list[str]:
    candidates: list[Any] = []
    for key in ("core_features", "features", "page_sections", "pages", "requirements"):
        value = blueprint.get(key, [])
        if isinstance(value, str):
            candidates.append(value)
        elif isinstance(value, (list, tuple)):
            candidates.extend(value)
    result: list[str] = []
    seen: set[str] = set()
    ignored = {"home", "homepage", "about", "contact", "services", "footer", "header", "navigation"}
    for item in candidates:
        label = " ".join(str(item or "").split()).strip()
        key = _normalise(label)
        if not key or key in ignored or key in seen:
            continue
        # Ignore excessively broad or unbounded user-provided strings.
        if len(label) > 120:
            label = label[:120].rstrip()
            key = _normalise(label)
        seen.add(key)
        result.append(label)
        if len(result) >= MAX_REQUIREMENTS:
            break
    return result


def audit_generation_coverage(
    blueprint: Mapping[str, Any], files: Mapping[str, Any]
) -> dict[str, Any]:
    """Return transparent text-presence signals for requested features/pages.

    A requirement is considered "mentioned" when its normalized phrase appears
    in generated source, or when at least 70% of its meaningful words appear.
    This deliberately avoids a "implemented" status because text cannot prove
    functional behavior.
    """
    if not isinstance(blueprint, Mapping) or not isinstance(files, Mapping):
        return {
            "status": "not_assessed", "score": None,
            "requirements_checked": 0, "mentioned": [], "not_found": [],
            "notice": "Coverage could not be assessed from the supplied project data.",
        }

    source_parts = [str(value) for value in files.values() if isinstance(value, str)]
    source = _normalise(" ".join(source_parts)[:MAX_SOURCE_CHARS])
    requirements = _requirements(blueprint)
    mentioned: list[str] = []
    not_found: list[str] = []

    for label in requirements:
        phrase = _normalise(label)
        words = [word for word in phrase.split() if len(word) > 2]
        if not words:
            not_found.append(label)
            continue
        if phrase in source:
            mentioned.append(label)
            continue
        matched = sum(1 for word in set(words) if re.search(rf"\b{re.escape(word)}\b", source))
        if matched / len(set(words)) >= 0.7:
            mentioned.append(label)
        else:
            not_found.append(label)

    checked = len(requirements)
    score = round((len(mentioned) / checked) * 100) if checked else None
    return {
        "status": "signals_available" if checked else "no_requirements",
        "score": score,
        "requirements_checked": checked,
        "mentioned": mentioned,
        "not_found": not_found,
        "notice": (
            "Text-presence heuristic only. A mentioned requirement is not proof of a working feature; "
            "review the generated UI and test its behavior before deployment."
        ),
    }
