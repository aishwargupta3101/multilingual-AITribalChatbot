"""Phase 11.1: provider-agnostic website design brief validation.

This module is intentionally isolated: it does not call an LLM, write files,
execute generated code, or change existing application routes. A later adapter
can pass model output through parse_design_spec before preview/export.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List

MAX_PROMPT_CHARS = 8_000
MAX_SECTIONS = 12
MAX_FEATURES = 20
_ALLOWED_LAYOUTS = {"minimal", "modern", "editorial", "dashboard", "ecommerce", "portfolio"}
_ALLOWED_TONES = {"professional", "friendly", "playful", "luxury", "technical", "community"}
_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


class WebsiteDesignValidationError(ValueError):
    """Raised when a request or model-produced design spec is unsafe/invalid."""


def normalize_design_request(prompt: str) -> str:
    if not isinstance(prompt, str):
        raise WebsiteDesignValidationError("Describe the website using text.")
    cleaned = " ".join(prompt.split())
    if not cleaned:
        raise WebsiteDesignValidationError("Website description cannot be empty.")
    if len(cleaned) > MAX_PROMPT_CHARS:
        raise WebsiteDesignValidationError(
            f"Website description must be {MAX_PROMPT_CHARS} characters or fewer."
        )
    return cleaned


def build_design_prompt(user_prompt: str) -> str:
    """Build a constrained instruction for an injected LLM provider."""
    request = normalize_design_request(user_prompt)
    schema = {
        "site_name": "string",
        "purpose": "string",
        "target_audience": "string",
        "layout_style": "minimal|modern|editorial|dashboard|ecommerce|portfolio",
        "tone": "professional|friendly|playful|luxury|technical|community",
        "colors": {"primary": "#RRGGBB", "secondary": "#RRGGBB", "accent": "#RRGGBB", "background": "#RRGGBB"},
        "typography": {"heading": "string", "body": "string"},
        "pages": ["string"],
        "sections": [{"name": "string", "goal": "string", "components": ["string"]}],
        "features": ["string"],
        "responsive_requirements": ["string"],
        "accessibility_requirements": ["string"],
    }
    return (
        "You are a senior product designer. Convert the user's description into a "
        "practical website design specification. Return ONLY valid JSON matching "
        "this schema; do not include Markdown fences or executable code.\n"
        f"SCHEMA: {json.dumps(schema, ensure_ascii=False)}\n"
        "Rules: use semantic page/section names; keep scope realistic; include mobile "
        "responsiveness and keyboard/accessibility requirements; never invent real "
        "business credentials, customer testimonials, legal claims, or integrations.\n"
        f"USER DESCRIPTION: {request}"
    )


def _required_text(data: Dict[str, Any], key: str, max_len: int = 240) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise WebsiteDesignValidationError(f"'{key}' must be a non-empty string.")
    value = " ".join(value.split())
    if len(value) > max_len:
        raise WebsiteDesignValidationError(f"'{key}' exceeds {max_len} characters.")
    return value


def _string_list(value: Any, field: str, maximum: int, item_max: int = 100) -> List[str]:
    if not isinstance(value, list) or not value or len(value) > maximum:
        raise WebsiteDesignValidationError(f"'{field}' must contain 1 to {maximum} items.")
    result = []
    for item in value:
        if not isinstance(item, str) or not item.strip() or len(item.strip()) > item_max:
            raise WebsiteDesignValidationError(f"Every '{field}' item must be a non-empty string of at most {item_max} characters.")
        result.append(" ".join(item.split()))
    return result


def parse_design_spec(raw: Any) -> Dict[str, Any]:
    """Parse and strictly validate model output before it is shown or persisted."""
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise WebsiteDesignValidationError("Design output must be valid JSON.") from exc
    else:
        data = raw
    if not isinstance(data, dict):
        raise WebsiteDesignValidationError("Design output must be a JSON object.")

    layout = data.get("layout_style")
    tone = data.get("tone")
    if layout not in _ALLOWED_LAYOUTS:
        raise WebsiteDesignValidationError("Unsupported layout_style.")
    if tone not in _ALLOWED_TONES:
        raise WebsiteDesignValidationError("Unsupported tone.")

    colors = data.get("colors")
    if not isinstance(colors, dict):
        raise WebsiteDesignValidationError("'colors' must be an object.")
    normalized_colors = {}
    for name in ("primary", "secondary", "accent", "background"):
        color = colors.get(name)
        if not isinstance(color, str) or not _HEX_COLOR.fullmatch(color):
            raise WebsiteDesignValidationError(f"'colors.{name}' must be a six-digit hex color.")
        normalized_colors[name] = color.upper()

    typography = data.get("typography")
    if not isinstance(typography, dict):
        raise WebsiteDesignValidationError("'typography' must be an object.")
    normalized_typography = {
        "heading": _required_text(typography, "heading", 80),
        "body": _required_text(typography, "body", 80),
    }

    sections_raw = data.get("sections")
    if not isinstance(sections_raw, list) or not sections_raw or len(sections_raw) > MAX_SECTIONS:
        raise WebsiteDesignValidationError(f"'sections' must contain 1 to {MAX_SECTIONS} items.")
    sections = []
    for index, section in enumerate(sections_raw):
        if not isinstance(section, dict):
            raise WebsiteDesignValidationError(f"sections[{index}] must be an object.")
        sections.append({
            "name": _required_text(section, "name", 80),
            "goal": _required_text(section, "goal", 240),
            "components": _string_list(section.get("components"), f"sections[{index}].components", 10, 80),
        })

    features = _string_list(data.get("features"), "features", MAX_FEATURES, 120)
    return {
        "site_name": _required_text(data, "site_name", 100),
        "purpose": _required_text(data, "purpose", 300),
        "target_audience": _required_text(data, "target_audience", 200),
        "layout_style": layout,
        "tone": tone,
        "colors": normalized_colors,
        "typography": normalized_typography,
        "pages": _string_list(data.get("pages"), "pages", MAX_SECTIONS, 80),
        "sections": sections,
        "features": features,
        "responsive_requirements": _string_list(data.get("responsive_requirements"), "responsive_requirements", 10, 160),
        "accessibility_requirements": _string_list(data.get("accessibility_requirements"), "accessibility_requirements", 10, 160),
    }
