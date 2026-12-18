import json
import pytest

from backend.services.website_design_intelligence import (
    WebsiteDesignValidationError,
    build_design_prompt,
    normalize_design_request,
    parse_design_spec,
)


@pytest.fixture
def valid_spec():
    return {
        "site_name": "Community Market",
        "purpose": "Help local customers discover products and services.",
        "target_audience": "Local residents and small businesses",
        "layout_style": "ecommerce",
        "tone": "friendly",
        "colors": {"primary": "#123456", "secondary": "#234567", "accent": "#345678", "background": "#FFFFFF"},
        "typography": {"heading": "Inter", "body": "Inter"},
        "pages": ["Home", "Products", "Contact"],
        "sections": [{"name": "Hero", "goal": "Explain the store value.", "components": ["headline", "call to action"]}],
        "features": ["Product search", "Responsive navigation"],
        "responsive_requirements": ["Mobile-first layout"],
        "accessibility_requirements": ["Keyboard navigation", "Visible focus states"],
    }


def test_normalize_request_collapses_whitespace():
    assert normalize_design_request("  Build  a\nsite ") == "Build a site"


def test_empty_request_rejected():
    with pytest.raises(WebsiteDesignValidationError):
        normalize_design_request("  ")


def test_oversized_request_rejected():
    with pytest.raises(WebsiteDesignValidationError):
        normalize_design_request("x" * 8001)


def test_prompt_contains_json_only_contract():
    prompt = build_design_prompt("Build a community marketplace")
    assert "ONLY valid JSON" in prompt
    assert "USER DESCRIPTION: Build a community marketplace" in prompt


def test_valid_spec_parses_from_dict(valid_spec):
    result = parse_design_spec(valid_spec)
    assert result["site_name"] == "Community Market"
    assert result["colors"]["background"] == "#FFFFFF"


def test_valid_spec_parses_from_json(valid_spec):
    assert parse_design_spec(json.dumps(valid_spec))["layout_style"] == "ecommerce"


def test_invalid_layout_rejected(valid_spec):
    valid_spec["layout_style"] = "arbitrary-html"
    with pytest.raises(WebsiteDesignValidationError):
        parse_design_spec(valid_spec)


def test_invalid_color_rejected(valid_spec):
    valid_spec["colors"]["primary"] = "red; background:url(x)"
    with pytest.raises(WebsiteDesignValidationError):
        parse_design_spec(valid_spec)


def test_too_many_sections_rejected(valid_spec):
    valid_spec["sections"] = [valid_spec["sections"][0]] * 13
    with pytest.raises(WebsiteDesignValidationError):
        parse_design_spec(valid_spec)


def test_malformed_json_rejected():
    with pytest.raises(WebsiteDesignValidationError):
        parse_design_spec("{not-json}")
