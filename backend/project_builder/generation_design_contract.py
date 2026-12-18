"""Deterministic design and interaction contract for multi-file generation prompts.

This module only turns an already validated website blueprint into bounded prompt
instructions. It does not call providers, fetch URLs, execute generated code, or
change the project's selected technology stack.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def _clean_text(value: Any, limit: int = 240) -> str:
    text = " ".join(str(value or "").split())
    return text[:limit]


def _items(value: Any, *, limit: int = 12, item_limit: int = 160) -> list[str]:
    if isinstance(value, str):
        values = [value]
    elif isinstance(value, (list, tuple)):
        values = list(value)
    else:
        values = []
    result: list[str] = []
    seen: set[str] = set()
    for item in values:
        text = _clean_text(item, item_limit)
        key = text.casefold()
        if text and key not in seen:
            result.append(text)
            seen.add(key)
        if len(result) >= limit:
            break
    return result


def build_generation_design_contract(
    blueprint: Mapping[str, Any], target: str = "multi_file"
) -> str:
    """Build bounded, provider-neutral visual and UX requirements from a blueprint."""
    if not isinstance(blueprint, Mapping):
        blueprint = {}

    project_name = _clean_text(blueprint.get("project_name"), 100) or "Website project"
    design_style = _clean_text(blueprint.get("design_style"), 220) or "Distinctive, brand-led design"
    visual_direction = _clean_text(blueprint.get("visual_direction"), 260) or "Relevant imagery and varied layouts"
    typography = _clean_text(blueprint.get("typography"), 180) or "Readable modern typography"
    motion = _clean_text(blueprint.get("motion_direction"), 180) or "Subtle purposeful motion"
    palette = _items(blueprint.get("color_palette"), limit=8, item_limit=40)
    pages = _items(blueprint.get("pages"), limit=14)
    sections = _items(blueprint.get("page_sections"), limit=16)
    features = _items(blueprint.get("core_features") or blueprint.get("features"), limit=20)
    languages = _items(blueprint.get("site_languages"), limit=8, item_limit=60)
    notes = _clean_text(blueprint.get("design_notes"), 500)
    mode = _clean_text(blueprint.get("builder_mode"), 30) or "business"
    target = "react_fastapi" if target == "react_fastapi" else "html_css_js"

    lines = [
        "GENERATION DESIGN CONTRACT (follow this alongside the project blueprint):",
        f"- Project identity: {project_name}.",
        f"- Art direction: {design_style}.",
        f"- Visual direction: {visual_direction}.",
        f"- Typography direction: {typography}.",
        f"- Motion direction: {motion}; respect prefers-reduced-motion.",
        f"- Builder mode: {mode}; output target: {target}.",
    ]
    if palette:
        lines.append("- Brand palette (use consistently; do not replace arbitrarily): " + ", ".join(palette) + ".")
    if pages:
        lines.append("- Required pages/routes: " + "; ".join(pages) + ".")
    if sections:
        lines.append("- Required page sections: " + "; ".join(sections) + ".")
    if features:
        lines.append("- Required user-facing capabilities: " + "; ".join(features) + ".")
    if languages:
        lines.append("- Required site languages/locales: " + ", ".join(languages) + ". Preserve correct language metadata and avoid hard-coding all UI copy to English when multiple locales are requested.")
    if notes:
        lines.append("- Additional design notes: " + notes)

    lines.extend([
        "VISUAL QUALITY:",
        "- Establish reusable color, spacing, typography, radius, shadow and content-width tokens; reuse them across every page and component.",
        "- Create a clear visual hierarchy with a distinctive hero, intentional section rhythm, varied but coherent layouts, and strong readable contrast.",
        "- Avoid generic repeated card grids, oversized gradients, random emoji icons, excessive pill shapes, and decorative elements that compete with content.",
        "- Use relevant image assets only where they support the brief; provide descriptive alt text and stable layout dimensions. Do not invent local asset paths.",
        "- Keep navigation, buttons, forms, tables, dialogs, cards and feedback states visually consistent.",
        "RESPONSIVE AND ACCESSIBLE UX:",
        "- Design mobile-first and verify layouts conceptually at 360px, 768px and 1280px widths; prevent horizontal overflow.",
        "- Use semantic landmarks, correctly nested headings, explicit form labels, keyboard-operable controls, visible focus indicators and accessible names.",
        "- Ensure text and controls have sufficient contrast and touch targets are comfortably usable on mobile.",
        "FUNCTIONALITY:",
        "- Every visible primary action must have a meaningful implemented behavior or a clearly explained disabled/unconfigured state; do not use dead # links.",
        "- Connect frontend controls to the matching API contract when a backend endpoint is generated; keep request paths, methods and payload shapes consistent across files.",
        "- Include loading, success, empty and error states for asynchronous actions; validate user input and show actionable feedback.",
        "- Do not pretend that authentication, payments, messaging, maps or third-party services are live without real configuration. Provide safe integration points and setup notes instead.",
        "- Keep generated code maintainable and split responsibilities cleanly; do not silently remove blueprint requirements to simplify the implementation.",
    ])
    return "\n".join(lines)
