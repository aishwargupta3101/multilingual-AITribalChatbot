"""Deterministic Website Builder planner for Quick, Business and Full-Stack modes."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from backend.project_builder.catalog import STACKS
from backend.project_builder.schemas import WebsitePlanRequest


class WebsiteBlueprint(BaseModel):
    project_name: str
    summary: str
    builder_mode: Literal["quick", "business", "fullstack"] = "quick"
    target_users: list[str] = Field(default_factory=list)
    frontend: str
    backend: str
    database: str
    core_features: list[str] = Field(default_factory=list)
    pages: list[str] = Field(default_factory=list)
    requirements: list[str] = Field(default_factory=list)
    architecture: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    design_style: str = "Distinctive, premium, brand-led design"
    color_palette: list[str] = Field(default_factory=list)
    typography: str = "Modern, highly readable typography"
    motion_direction: str = "Subtle purposeful transitions and hover states"
    visual_direction: str = "Relevant imagery and varied editorial layouts"
    page_sections: list[str] = Field(default_factory=list)
    business_category: str = "general"
    country_code: str = "IN"
    currency: str = "INR"
    india_business_features: list[str] = Field(default_factory=list)
    site_languages: list[str] = Field(default_factory=lambda: ["English"])
    default_language: str = "English"
    pwa_enabled: bool = False
    reference_url: str | None = None
    design_notes: str = ""

    @model_validator(mode="after")
    def validate_stack(self):
        valid_frontends = {item["id"] for item in STACKS["frontend"].values()}
        valid_backends = {item["id"] for item in STACKS["backend"].values()}
        valid_databases = {item["id"] for item in STACKS["database"].values()}
        # "none" is a valid explicit choice only for Quick Website.
        if self.frontend not in valid_frontends:
            raise ValueError(f"Unsupported frontend: {self.frontend}")
        if self.backend not in valid_backends:
            raise ValueError(f"Unsupported backend: {self.backend}")
        if self.database not in valid_databases:
            raise ValueError(f"Unsupported database: {self.database}")
        if self.builder_mode != "quick" and (self.backend == "none" or self.database == "none"):
            raise ValueError("Business Website and Full-Stack Application require a backend and database.")
        return self


def get_stack_options() -> dict:
    return {
        category: [
            {"name": name, "id": details["id"], "description": details["description"]}
            for name, details in entries.items()
        ]
        for category, entries in STACKS.items()
    }


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return (slug or "my-website")[:60]


INDIA_FEATURE_LABELS = {
    "upi_payments": "UPI-enabled payment gateway integration point",
    "gst_invoices": "GST-ready configurable tax invoices",
    "whatsapp_updates": "WhatsApp customer enquiry and order-update integration point",
    "cash_on_delivery": "Cash-on-delivery order workflow",
    "shipping_workflows": "Shipping provider and order-tracking workflow",
    "inventory_management": "Inventory and stock movement management",
    "customer_management": "Customer profiles and customer management",
    "staff_roles": "Staff accounts and role-based permissions",
    "sales_reports": "Sales, order and inventory reporting",
}


def _features(description: str, builder_mode: str, india_features: list[str] | None = None) -> list[str]:
    text = description.lower()
    rules = [
        ("Product catalogue", ("product", "catalogue", "catalog", "shop", "store", "items")),
        ("Search and filtering", ("search", "filter", "sort")),
        ("Shopping cart", ("cart", "basket", "add to cart")),
        ("Checkout workflow", ("checkout", "order", "purchase")),
        ("Customer enquiry form", ("contact", "whatsapp", "enquiry", "inquiry")),
        ("User accounts", ("login", "sign up", "account", "register", "authentication")),
        ("Role-based access", ("role", "staff", "admin", "teacher", "student", "manager")),
        ("Admin dashboard", ("admin", "dashboard", "inventory", "manage")),
        ("Promotional sections", ("promotion", "offer", "discount", "banner")),
        ("Booking workflow", ("booking", "appointment", "reservation")),
        ("Blog and articles", ("blog", "article", "news")),
        ("Gallery or portfolio", ("gallery", "portfolio")),
        ("Form validation and feedback", ("form", "validation", "submit")),
        ("Analytics and reporting", ("analytics", "report", "sales report", "statistics")),
        ("Customer and order management", ("customer", "order management", "order tracking")),
        ("Payment-provider integration point", ("payment", "razorpay", "stripe", "checkout")),
        ("API integration", ("api", "integration", "webhook")),
    ]
    result = [label for label, words in rules if any(word in text for word in words)]
    if builder_mode in {"business", "fullstack"}:
        for required in ("User accounts", "Admin dashboard", "Database-backed application data", "Server API"):
            if required not in result:
                result.append(required)
    for feature_key in india_features or []:
        label = INDIA_FEATURE_LABELS.get(feature_key)
        if label and label not in result:
            result.append(label)
    if not result:
        result = ["Responsive navigation", "Clear information sections", "Contact or enquiry interface"]
    return result[:24]


def _pages(description: str, builder_mode: str, india_features: list[str] | None = None) -> list[str]:
    text = description.lower()
    result = ["Home"]
    rules = [
        ("Products", ("product", "shop", "store", "e-commerce", "ecommerce", "grocery")),
        ("Cart", ("cart", "basket")),
        ("Checkout", ("checkout", "order")),
        ("About", ("about", "company", "business")),
        ("Services", ("service",)),
        ("Contact", ("contact", "whatsapp", "enquiry", "inquiry")),
        ("Login / Account", ("login", "account", "register", "sign up")),
        ("Admin Dashboard", ("admin", "dashboard", "manage")),
        ("Blog", ("blog", "article", "news")),
        ("Gallery", ("gallery", "portfolio")),
        ("Reports / Analytics", ("report", "analytics", "sales")),
    ]
    for page, words in rules:
        if any(word in text for word in words) and page not in result:
            result.append(page)
    if builder_mode in {"business", "fullstack"}:
        for page in ("Login / Registration", "Admin Dashboard", "Account Settings"):
            if page not in result:
                result.append(page)
    feature_pages = {
        "inventory_management": "Inventory Management",
        "customer_management": "Customer Management",
        "shipping_workflows": "Orders and Shipping",
        "gst_invoices": "GST Invoices",
        "sales_reports": "Business Reports",
        "staff_roles": "Staff Management",
    }
    for key, page in feature_pages.items():
        if key in (india_features or []) and page not in result:
            result.append(page)
    if "Contact" not in result:
        result.append("Contact")
    return result[:18]


def _design(description: str) -> tuple[list[str], str]:
    text = description.lower()
    if any(x in text for x in ("grocery", "food", "organic", "farm", "natural")):
        return (["#174D35", "#2F855A", "#F4F7EF", "#F0B84B"], "Fresh, trustworthy grocery identity with warm natural accents")
    if any(x in text for x in ("technology", "software", "saas", "ai", "dashboard")):
        return (["#172554", "#2563EB", "#F8FAFC", "#22D3EE"], "Modern technology product with crisp contrast and restrained gradients")
    if any(x in text for x in ("luxury", "premium", "jewellery", "jewelry", "fashion")):
        return (["#171717", "#B9975B", "#F7F4EE", "#FFFFFF"], "Premium editorial identity with elegant restrained detailing")
    return (["#174D35", "#2F855A", "#F7F8F5", "#E8C779"], "Clean, confident business identity with a distinctive accent palette")


def _valid_ids(category: str) -> set[str]:
    return {item["id"] for item in STACKS[category].values()}


def _select_stack(request: WebsitePlanRequest) -> tuple[str, str, str]:
    if request.builder_mode == "quick":
        return "html_css_js", "none", "none"
    if request.mode == "custom":
        frontend, backend, database = request.frontend, request.backend, request.database
    elif request.builder_mode == "business":
        frontend, backend, database = "nextjs", "node_express", "mongodb"
    else:
        frontend, backend, database = "nextjs", "node_express", "postgresql"

    if frontend not in _valid_ids("frontend"):
        frontend = "nextjs"
    if backend not in _valid_ids("backend"):
        backend = "node_express"
    if database == "auto" or database not in _valid_ids("database"):
        database = "mongodb" if request.builder_mode == "business" else "postgresql"
    return frontend, backend, database


async def create_ai_blueprint(request: WebsitePlanRequest) -> WebsiteBlueprint:
    """Create a validated plan. Generation provider calls happen separately."""
    description = re.sub(r"\s+", " ", request.description or "").strip()
    if not description:
        raise ValueError("Please describe the website you want to create.")

    frontend, backend, database = _select_stack(request)
    palette, design_style = _design(description)
    mode = request.builder_mode
    india_features = list(request.india_business_features) if mode in {"business", "fullstack"} else []
    site_languages = list(request.site_languages or ["English"])
    features = _features(description, mode, india_features)
    pages = _pages(description, mode, india_features)
    name_words = re.findall(r"[A-Za-z0-9]+", description)
    project_name = _slugify(" ".join(name_words[:6])) if name_words else "my-website"

    if mode == "quick":
        architecture = [
            "Delivery: one self-contained index.html with inline CSS and JavaScript.",
            "Runs by opening the file directly in a modern browser.",
            "No server-side authentication, database persistence or real payment processing.",
        ]
        assumptions = [
            "Quick Website creates a polished frontend prototype or simple brochure website.",
            "Forms, cart state and other browser interactions may use local browser storage only.",
            "Secure accounts, shared data, payments and server workflows require Business Website or Full-Stack Application mode.",
        ]
    elif mode == "business":
        architecture = [
            f"Frontend: {frontend}", f"Backend: {backend}", f"Database: {database}",
            "Multi-file application project with server-side API routes.",
            "Account, admin and business workflows should be implemented server-side, not simulated in browser-only code.",
            "Use environment variables for service credentials and provide an .env.example file.",
        ]
        assumptions = [
            "Business Website targets a real business workflow such as products, bookings, customers, orders or services.",
            "Any third-party payment, email, SMS or storage service must be configured by the project owner using documented environment variables.",
            "Generated code must clearly document setup steps and any external service that still needs credentials or provisioning.",
        ]
    else:
        architecture = [
            f"Frontend: {frontend}", f"Backend: {backend}", f"Database: {database}",
            "Full-stack multi-file application with client, server API and database integration points.",
            "Authentication and authorization must be enforced on the server for protected routes and data.",
            "Include environment configuration examples, database schema or migrations, and local setup instructions.",
        ]
        assumptions = [
            "Full-Stack Application is intended to be a configurable application, not only a visual website.",
            "External payment, email, OAuth, storage and hosting services require owner-supplied credentials and setup.",
            "Generated source must not contain secrets or claim an external service is connected before configuration.",
        ]

    # Build explicit requirements for selected India-first capabilities.
    india_requirements: list[str] = []
    india_assumptions: list[str] = []
    if "upi_payments" in india_features:
        india_requirements.extend([
            "Create a server-side adapter for an India-capable payment gateway with UPI support; use owner-supplied credentials in environment variables.",
            "Create payment orders server-side, verify provider signatures/webhooks, handle idempotency, and never trust client-side payment-success flags.",
        ])
        india_assumptions.append("UPI payments remain in test/sandbox mode until the business owner connects and verifies a payment-gateway account.")
    if "gst_invoices" in india_features:
        india_requirements.extend([
            "Create GST-ready invoices with configurable business GSTIN, customer details, invoice numbering, HSN/SAC fields and tax breakdown fields as applicable.",
            "Do not hardcode GST rates or claim tax compliance; tax profiles and rates must be configured and verified by the business owner or their tax professional.",
        ])
        india_assumptions.append("GST calculations and invoice settings require owner-verified tax configuration before production use.")
    if "whatsapp_updates" in india_features:
        india_requirements.extend([
            "Provide a server-side WhatsApp Business Platform/Cloud API integration adapter with environment-variable configuration and webhook verification.",
            "Only send transactional messages to customers with appropriate consent and use approved message templates where required.",
        ])
        india_assumptions.append("WhatsApp messages require a business account, provider approval, configured credentials and applicable customer consent.")
    if "cash_on_delivery" in india_features:
        india_requirements.append("Implement cash-on-delivery as an explicit payment method with order, fulfilment, delivery and collection status transitions.")
    if "shipping_workflows" in india_features:
        india_requirements.append("Create a shipping-provider adapter boundary, shipment records and tracking events; do not claim carrier connectivity until credentials and provider configuration are supplied.")
        india_assumptions.append("Live shipping labels and tracking require a configured shipping provider account.")
    if "inventory_management" in india_features:
        india_requirements.extend([
            "Implement persistent product stock, stock adjustments, low-stock alerts and order-linked inventory transactions.",
            "Prevent overselling using server-side stock checks and transactional updates where supported by the selected database.",
        ])
    if "customer_management" in india_features:
        india_requirements.append("Implement customer profiles, order history and privacy-conscious access controls; customers may only access their own records.")
    if "staff_roles" in india_features:
        india_requirements.append("Implement separate staff roles and least-privilege authorization on every protected server-side action.")
    if "sales_reports" in india_features:
        india_requirements.append("Provide date-filtered sales, order, inventory and payment reports with clearly defined totals and export controls.")

    language_requirements = []
    if len(site_languages) > 1:
        language_requirements.extend([
            "Implement a visible language selector and locale-aware routing or state for all selected languages.",
            "Keep user-facing strings in translation dictionaries or locale files; do not scatter translated strings throughout components.",
            "Provide a default-language fallback for missing translations and preserve the selected language across navigation.",
            "Translate navigation, forms, validation messages, product/service content and key transactional screens for every selected language.",
        ])
    if request.pwa_enabled and mode in {"business", "fullstack"}:
        language_requirements.extend([
            "Add installable PWA support with a web app manifest, service-worker registration, suitable icon placeholders and an offline fallback page.",
            "Use a conservative cache strategy that does not cache private account data, payment responses or authenticated API responses.",
            "Document that production PWA installation requires HTTPS and owner-supplied final app icons and metadata.",
        ])

    if request.reference_url:
        india_assumptions.append(
            "A reference URL was supplied as design context. The backend does not crawl or screenshot the URL in this phase; use it only as a user-provided visual reference and do not copy proprietary branding or text."
        )

    base_requirements = [
        "Responsive desktop, tablet and mobile layouts.",
        "Accessible semantic markup, readable contrast and keyboard focus states.",
        "Every visible control must have a meaningful implemented behavior.",
        "Never expose API keys, passwords or private credentials in browser code.",
        "Do not fake secure authentication, payment processing or persistent database writes.",
        "Provide loading, empty, success and error states for interactive workflows.",
    ]

    return WebsiteBlueprint.model_validate({
        "project_name": project_name,
        "summary": description[:500],
        "builder_mode": mode,
        "target_users": ["Website visitors", "Customers or members", "Site administrators"],
        "frontend": frontend,
        "backend": backend,
        "database": database,
        "core_features": features,
        "pages": pages,
        "architecture": architecture,
        "assumptions": assumptions,
        "design_style": design_style,
        "color_palette": palette,
        "typography": "Pair a distinctive display heading with a highly legible sans-serif body font.",
        "motion_direction": "Use restrained transitions, purposeful hover feedback and respect reduced-motion preferences.",
        "visual_direction": "Use relevant imagery, clear content hierarchy and varied section compositions.",
        "page_sections": ["Hero", "Key benefits", "Main offering", "How it works", "Trust signals", "Contact", "Footer"],
        "business_category": request.business_category,
        "country_code": "IN",
        "currency": "INR",
        "india_business_features": india_features,
        "site_languages": site_languages,
        "default_language": site_languages[0],
        "pwa_enabled": bool(request.pwa_enabled and mode in {"business", "fullstack"}),
        "reference_url": request.reference_url,
        "design_notes": request.design_notes,
        "requirements": [*base_requirements, *india_requirements, *language_requirements],
        "assumptions": [*assumptions, *india_assumptions],
    })
