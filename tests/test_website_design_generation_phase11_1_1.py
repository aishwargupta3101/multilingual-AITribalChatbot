import json
import pytest
from langchain_core.messages import AIMessage

from backend.services.website_design_generation import (
    WebsiteDesignGenerationError,
    generate_design_spec,
)


def valid_spec():
    return {
        "site_name": "Community Store",
        "purpose": "Help local customers discover products",
        "target_audience": "Local customers",
        "layout_style": "ecommerce",
        "tone": "friendly",
        "colors": {
            "primary": "#123456",
            "secondary": "#234567",
            "accent": "#345678",
            "background": "#FFFFFF",
        },
        "typography": {"heading": "Inter", "body": "Arial"},
        "pages": ["Home", "Products"],
        "sections": [
            {"name": "Hero", "goal": "Introduce the store", "components": ["Heading", "CTA"]}
        ],
        "features": ["Product search"],
        "responsive_requirements": ["Mobile-first layout"],
        "accessibility_requirements": ["Keyboard navigation"],
    }


class FakeLLM:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.messages = None

    async def ainvoke(self, messages):
        self.messages = messages
        if self.error:
            raise self.error
        return self.response


@pytest.mark.asyncio
async def test_generates_and_validates_design_spec():
    llm = FakeLLM(AIMessage(content=json.dumps(valid_spec())))
    result = await generate_design_spec(llm, "Build a friendly local store website")
    assert result["site_name"] == "Community Store"
    assert llm.messages and len(llm.messages) == 2


@pytest.mark.asyncio
async def test_rejects_missing_llm():
    with pytest.raises(WebsiteDesignGenerationError, match="async LLM client"):
        await generate_design_spec(None, "Build a site")


@pytest.mark.asyncio
async def test_rejects_invalid_model_json():
    llm = FakeLLM(AIMessage(content="not json"))
    with pytest.raises(WebsiteDesignGenerationError, match="failed validation"):
        await generate_design_spec(llm, "Build a site")


@pytest.mark.asyncio
async def test_rejects_invalid_spec_fields():
    spec = valid_spec()
    spec["layout_style"] = "unsafe"
    llm = FakeLLM(AIMessage(content=json.dumps(spec)))
    with pytest.raises(WebsiteDesignGenerationError, match="failed validation"):
        await generate_design_spec(llm, "Build a site")


@pytest.mark.asyncio
async def test_wraps_provider_error_without_leaking_details():
    llm = FakeLLM(error=RuntimeError("private provider response and token"))
    with pytest.raises(WebsiteDesignGenerationError, match="provider failed") as exc:
        await generate_design_spec(llm, "Build a site")
    assert "private provider response" not in str(exc.value)


@pytest.mark.asyncio
async def test_timeout_is_reported():
    import asyncio

    class SlowLLM:
        async def ainvoke(self, messages):
            await asyncio.sleep(0.05)

    with pytest.raises(WebsiteDesignGenerationError, match="timeout"):
        await generate_design_spec(SlowLLM(), "Build a site", timeout_seconds=0.001)


@pytest.mark.asyncio
async def test_rejects_invalid_timeout():
    llm = FakeLLM(AIMessage(content=json.dumps(valid_spec())))
    with pytest.raises(ValueError, match="timeout_seconds"):
        await generate_design_spec(llm, "Build a site", timeout_seconds=0)


@pytest.mark.asyncio
async def test_accepts_plain_string_response():
    llm = FakeLLM(json.dumps(valid_spec()))
    result = await generate_design_spec(llm, "Build a site")
    assert result["layout_style"] == "ecommerce"
