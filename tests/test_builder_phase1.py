"""Lightweight tests for Tribal AI Website Builder Phase 1.

Run from the package root with:
    PYTHONPATH=. python tests/test_builder_phase1.py
"""
import asyncio

from backend.project_builder.schemas import WebsitePlanRequest
from backend.project_builder.ai_planner import create_ai_blueprint
from backend.project_builder.v0_client import _build_user_prompt, _build_system_prompt


async def run_tests():
    # Legacy/Quick mode still returns the single-file browser stack.
    quick_request = WebsitePlanRequest(
        description="Create a personal portfolio website",
        builder_mode="quick",
        site_languages=["English", "Hindi"],
        pwa_enabled=True,
    )
    quick = await create_ai_blueprint(quick_request)
    assert quick.builder_mode == "quick"
    assert (quick.frontend, quick.backend, quick.database) == ("html_css_js", "none", "none")
    assert quick.pwa_enabled is False
    assert quick.site_languages == ["English", "Hindi"]
    assert quick.default_language == "English"

    # Indian Business-in-a-Box planning adds the chosen modules to the blueprint.
    business_request = WebsitePlanRequest(
        description="Create an online grocery business with catalogue, cart and customer login",
        builder_mode="business",
        business_category="grocery",
        india_business_features=[
            "upi_payments", "gst_invoices", "whatsapp_updates", "cash_on_delivery",
            "shipping_workflows", "inventory_management", "customer_management",
            "staff_roles", "sales_reports",
        ],
        site_languages=["English", "Hindi", "Bengali"],
        pwa_enabled=True,
        reference_url="https://example.com",
        design_notes="Use a clear product grid and fresh green palette.",
    )
    business = await create_ai_blueprint(business_request)
    assert business.country_code == "IN" and business.currency == "INR"
    assert business.pwa_enabled is True
    assert len(business.india_business_features) == 9
    assert "GST Invoices" in business.pages
    assert any("WhatsApp Business" in item for item in business.requirements)
    assert any("service-worker" in item for item in business.requirements)
    assert len(business.site_languages) == 3
    assert business.default_language == "English"
    assert any("does not crawl" in item for item in business.assumptions)

    # Custom stack selection remains configurable.
    custom_request = WebsitePlanRequest(
        description="Build a SaaS application with tenant accounts and reports",
        builder_mode="fullstack",
        mode="custom",
        frontend="react",
        backend="fastapi",
        database="postgresql",
    )
    custom = await create_ai_blueprint(custom_request)
    assert (custom.frontend, custom.backend, custom.database) == ("react", "fastapi", "postgresql")

    # Reject non-web URL schemes and credential-bearing reference links.
    for invalid_url in ("file:///etc/passwd", "javascript:alert(1)", "https://user:pass@example.com"):
        try:
            WebsitePlanRequest(description="Build a business website", reference_url=invalid_url)
        except Exception:
            pass
        else:
            raise AssertionError(f"Invalid reference URL was accepted: {invalid_url}")

    # The provider receives all configuration as structured blueprint context.
    user_prompt = _build_user_prompt(business.model_dump())
    system_prompt = _build_system_prompt(business.model_dump())
    assert "upi_payments" in user_prompt
    assert "gst_invoices" in user_prompt
    assert "Hindi" in user_prompt
    assert "PWA REQUIREMENTS" in system_prompt
    assert "verify signatures/webhooks" in system_prompt

    print("PASS: Quick Website retains standalone HTML stack")
    print("PASS: Multilingual locale selection is represented in the blueprint")
    print("PASS: India-first modules add backend, payment, GST, WhatsApp and business requirements")
    print("PASS: PWA requirements are enabled only for multi-file modes")
    print("PASS: Custom frontend/backend/database selection remains intact")
    print("PASS: Unsafe reference URL forms are rejected")
    print("PASS: Generation prompts include the selected project configuration")


if __name__ == "__main__":
    asyncio.run(run_tests())
