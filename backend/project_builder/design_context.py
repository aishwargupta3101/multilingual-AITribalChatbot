"""Design-context compiler for Phase 11.2 website source generation.

This module converts the existing validated WebsiteBlueprint design fields into
a bounded, provider-neutral prompt section. It does not call an LLM or execute code.
"""
from __future__ import annotations

from typing import Any

MAX_CONTEXT_CHARS = 8_000
MAX_ITEMS = 24


def _clean_text(value: Any, limit: int = 800) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        value = ", ".join(" ".join(str(item).split()) for item in value[:MAX_ITEMS])
    return " ".join(str(value).split())[:limit]


def build_generation_design_context(blueprint: dict[str, Any]) -> str:
    """Build a concise design contract from existing blueprint fields."""
    if not isinstance(blueprint, dict):
        raise TypeError("blueprint must be a dictionary")

    fields = (
        ("Project", _clean_text(blueprint.get("project_name"), 120)),
        ("Purpose", _clean_text(blueprint.get("summary"), 500)),
        ("Target users", _clean_text(blueprint.get("target_users"))),
        ("Design style", _clean_text(blueprint.get("design_style"))),
        ("Color palette", _clean_text(blueprint.get("color_palette"), 300)),
        ("Typography", _clean_text(blueprint.get("typography"), 300)),
        ("Motion direction", _clean_text(blueprint.get("motion_direction"), 300)),
        ("Visual direction", _clean_text(blueprint.get("visual_direction"), 500)),
        ("Page sections", _clean_text(blueprint.get("page_sections"), 1200)),
        ("Design notes", _clean_text(blueprint.get("design_notes"), 1200)),
    )

    lines = [
        "DESIGN CONTRACT — FOLLOW THIS WHEN GENERATING THE ACTUAL SOURCE FILES",
        "Treat these as user-approved design constraints. Apply them consistently across every page and component.",
        "Do not merely describe the design: implement it in the generated HTML, CSS, JSX and other relevant source files.",
        "Keep all interactive controls functional and preserve the requested technology stack and application requirements.",
    ]
    lines.extend(f"- {label}: {value}" for label, value in fields if value)
    context = "\n".join(lines)
    return context[:MAX_CONTEXT_CHARS]


def merge_generation_instructions(
    blueprint: dict[str, Any],
    additional_instructions: str = "",
) -> str:
    """Combine design constraints and user instructions without mutating inputs."""
    design_context = build_generation_design_context(blueprint)
    user_context = _clean_text(additional_instructions, 6_000)
    sections = [design_context]
    if user_context:
        sections.extend([
            "ADDITIONAL USER INSTRUCTIONS",
            user_context,
        ])
    return "\n\n".join(sections)[:MAX_CONTEXT_CHARS]
