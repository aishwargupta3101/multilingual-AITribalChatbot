from backend.project_builder.generation_design_contract import build_generation_design_contract
from backend.project_builder.code_generator import _base_prompt


def test_contract_includes_blueprint_design_tokens_and_requirements():
    blueprint = {
        "project_name": "Fresh Basket",
        "builder_mode": "business",
        "design_style": "Fresh editorial grocery design",
        "visual_direction": "Natural product photography and clean layouts",
        "typography": "Readable sans serif",
        "motion_direction": "Subtle transitions",
        "color_palette": ["#174D35", "#F4F7EF"],
        "pages": ["Home", "Products", "Cart"],
        "page_sections": ["Featured products", "Customer reviews"],
        "core_features": ["Search and filtering", "Shopping cart"],
        "site_languages": ["English", "Hindi"],
    }
    contract = build_generation_design_contract(blueprint)
    assert "#174D35" in contract
    assert "Products" in contract
    assert "Shopping cart" in contract
    assert "English, Hindi" in contract
    assert "360px, 768px and 1280px" in contract
    assert "dead # links" in contract


def test_contract_is_bounded_and_handles_missing_or_malformed_values():
    contract = build_generation_design_contract({
        "project_name": "X" * 500,
        "pages": "Home",
        "color_palette": [None, "  #fff  ", "#fff"],
        "core_features": {"unexpected": "object"},
    })
    assert len(contract) < 6000
    assert "Home" in contract
    assert "#fff" in contract
    assert "object" not in contract


def test_base_prompt_includes_design_contract_without_changing_stack():
    blueprint = {
        "project_name": "Study Portal",
        "builder_mode": "fullstack",
        "frontend": "react",
        "backend": "fastapi",
        "database": "postgresql",
        "pages": ["Dashboard", "Courses"],
        "color_palette": ["#172554", "#2563EB"],
    }
    prompt = _base_prompt(blueprint, "Keep the existing stack", "src/App.jsx", "React JSX")
    assert "GENERATION DESIGN CONTRACT" in prompt
    assert "react_fastapi" in prompt
    assert "Dashboard" in prompt
    assert "Keep the existing stack" in prompt
    assert '"backend": "fastapi"' in prompt


def test_contract_does_not_fetch_or_claim_external_integrations():
    contract = build_generation_design_contract({"reference_url": "https://example.com"})
    assert "Do not pretend that authentication, payments" in contract
    assert "https://example.com" not in contract
