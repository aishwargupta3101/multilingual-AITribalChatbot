from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator, model_validator


BuilderMode = Literal["quick", "business", "fullstack"]
StackMode = Literal["automatic", "custom"]

IndiaBusinessFeature = Literal[
    "upi_payments",
    "gst_invoices",
    "whatsapp_updates",
    "cash_on_delivery",
    "shipping_workflows",
    "inventory_management",
    "customer_management",
    "staff_roles",
    "sales_reports",
]

SiteLanguage = Literal[
    "English", "Hindi", "Bengali", "Tamil", "Telugu", "Marathi",
    "Gujarati", "Kannada", "Malayalam", "Punjabi", "Odia", "Urdu",
    "Assamese", "Nepali", "Sanskrit", "Kashmiri", "Konkani",
    "Manipuri", "Bodo", "Santali",
]


class WebsitePlanRequest(BaseModel):
    description: str = Field(min_length=10, max_length=30000)
    # Keeps the earlier automatic/custom stack-selection contract intact.
    mode: StackMode = "automatic"
    # All modes remain inside the existing Tribal AI Website Builder.
    builder_mode: BuilderMode | None = None
    frontend: str = "auto"
    backend: str = "auto"
    database: str = "auto"

    # India-first business configuration. These are requirements passed to the
    # generated project; they do not connect third-party services by themselves.
    business_category: str = Field(default="general", min_length=2, max_length=80)
    india_business_features: list[IndiaBusinessFeature] = Field(default_factory=list, max_length=9)
    site_languages: list[SiteLanguage] = Field(default_factory=lambda: ["English"], max_length=8)
    pwa_enabled: bool = False

    # A reference URL is passed as text context to the generator. The backend
    # does not fetch it, crawl it, or take screenshots in this phase.
    reference_url: str | None = Field(default=None, max_length=500)
    design_notes: str = Field(default="", max_length=3000)

    @field_validator("reference_url")
    @classmethod
    def validate_reference_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        value = value.strip()
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("Reference URL must be a complete http:// or https:// URL.")
        if parsed.username or parsed.password:
            raise ValueError("Reference URLs must not contain usernames or passwords.")
        return value

    @field_validator("site_languages", mode="before")
    @classmethod
    def default_language_when_empty(cls, values):
        # A Streamlit multiselect can intentionally be cleared. Do not make
        # that harmless UI state fail the whole planning request.
        if values is None or values == [] or values == "":
            return ["English"]
        return values

    @field_validator("site_languages")
    @classmethod
    def unique_languages(cls, values: list[str]) -> list[str]:
        # Preserve user order while removing duplicates.
        return list(dict.fromkeys(values)) or ["English"]

    @model_validator(mode="after")
    def validate_custom_stack(self):
        # Backward compatibility: older clients used only automatic/custom.
        if self.builder_mode is None:
            self.builder_mode = "business" if self.mode == "custom" else "quick"

        if self.builder_mode == "quick" and self.mode == "automatic":
            self.frontend = "html_css_js"
            self.backend = "none"
            self.database = "none"
            # Features requiring server-side systems cannot be represented by
            # the one-file quick website. They remain configured in the UI but
            # are excluded from the quick-mode blueprint.
            return self

        if self.mode == "custom":
            if self.frontend == "auto":
                raise ValueError("Select a frontend for custom mode.")
            if self.backend in {"auto", "none"}:
                raise ValueError("Select a backend for Business Website and Full-Stack Application modes.")
            if self.database in {"auto", "none"}:
                raise ValueError("Select a database for Business Website and Full-Stack Application modes.")
        return self


class WebsitePlanResponse(BaseModel):
    project_name: str
    description: str
    mode: str
    frontend: str
    backend: str
    database: str
    features: list[str]
    architecture: list[str]
    generation_status: str = "planned"
