"""Bounded repair-and-revalidate flow for generated website source files.

Only JavaScript syntax errors detected by the code validator are eligible.
Generated source is never executed by this module.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from typing import Any

RepairCallback = Callable[[str, str, str], Awaitable[str]]
MAX_REPAIR_FILES = 3


async def repair_invalid_generated_files(
    files: Mapping[str, str],
    validation: dict[str, Any],
    repair_file: RepairCallback,
) -> tuple[dict[str, str], dict[str, Any]]:
    """Attempt one targeted repair per eligible file; preserve originals on failure."""
    repaired_files = dict(files)
    errors = validation.get("errors") or []
    eligible: dict[str, list[str]] = {}

    for item in errors:
        if not isinstance(item, dict):
            continue
        filename = str(item.get("file") or "")
        message = str(item.get("message") or "")
        if filename and (
            "JavaScript syntax error" in message
            or "Inline script #" in message
        ):
            eligible.setdefault(filename, []).append(message)

    attempted: list[str] = []
    repaired: list[str] = []
    failures: list[dict[str, str]] = []

    for filename, messages in list(eligible.items())[:MAX_REPAIR_FILES]:
        original = repaired_files.get(filename)
        if not isinstance(original, str) or not original.strip():
            failures.append({"file": filename, "message": "File is missing or empty; repair skipped."})
            continue

        instruction = (
            "Repair only the reported JavaScript syntax errors in this complete file. "
            "Preserve the existing design, content, routes, features, framework, and all working behavior. "
            "Do not remove features or replace sections with placeholders. "
            "Return the complete corrected file and no markdown fences.\n\n"
            "VALIDATOR DIAGNOSTICS:\n- " + "\n- ".join(messages[:8])
        )
        attempted.append(filename)
        try:
            candidate = await repair_file(filename, original, instruction)
            if not isinstance(candidate, str) or not candidate.strip():
                raise ValueError("Repair provider returned empty source.")
            repaired_files[filename] = candidate
            repaired.append(filename)
        except Exception as exc:
            failures.append({
                "file": filename,
                "message": f"Repair attempt failed ({type(exc).__name__}); original file preserved.",
            })

    report = {
        "attempted": attempted,
        "repaired": repaired,
        "failures": failures,
        "max_files_per_attempt": MAX_REPAIR_FILES,
        "scope": "syntax_error_repair_only",
    }
    return repaired_files, report
