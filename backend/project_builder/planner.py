"""Rule-based stack selection and project planning."""
import re

from backend.project_builder.catalog import STACKS
from backend.project_builder.schemas import WebsitePlanRequest


# Explicit, curated compatible combinations. The frontend is not restricted
# to the Tribal AI application's own Streamlit/FastAPI stack.
COMPATIBLE_STACKS = [
    ("html_css_js", "fastapi", "sqlite"),
    ("html_css_js", "node_express", "mongodb"),
    ("react", "node_express", "mongodb"),
    ("react", "fastapi", "postgresql"),
    ("nextjs", "node_express", "postgresql"),
    ("vue", "django", "postgresql"),
    ("angular", "spring_boot", "mysql"),
]


def get_name(category: str, item_id: str) -> str:
    for name, details in STACKS[category].items():
        if details["id"] == item_id:
            return name
    return item_id


def _select_automatic_stack(description: str) -> tuple[str, str, str]:
    text = description.lower()

    # Complex, stateful products need a component framework.
    complex_terms = (
        "e-commerce", "ecommerce", "online store", "shopping cart",
        "checkout", "inventory management", "saas", "multi-tenant",
        "customer portal", "admin dashboard", "analytics dashboard",
        "real-time", "real time", "booking platform", "marketplace",
    )
    enterprise_terms = ("enterprise", "java", "spring boot")
    seo_terms = ("seo", "content platform", "large blog", "server rendered")

    if any(term in text for term in enterprise_terms):
        return COMPATIBLE_STACKS[6]
    if any(term in text for term in seo_terms):
        return COMPATIBLE_STACKS[4]
    if any(term in text for term in complex_terms):
        return COMPATIBLE_STACKS[2]

    # Simple business sites, portfolios and landing pages use browser-native
    # HTML/CSS/JS and avoid unnecessary framework/build complexity.
    return COMPATIBLE_STACKS[0]


def select_stack(request: WebsitePlanRequest) -> tuple[str, str, str]:
    if request.mode == "custom":
        frontend = request.frontend
        backend = request.backend
        database = request.database if request.database != "auto" else "postgresql"
    else:
        frontend, backend, database = _select_automatic_stack(request.description)

    return (
        get_name("frontend", frontend),
        get_name("backend", backend),
        get_name("database", database),
    )


def extract_features(description: str) -> list[str]:
    keywords = {
        "authentication": ["login", "signup", "register", "authentication"],
        "admin dashboard": ["admin", "dashboard"],
        "payment integration": ["payment", "checkout", "billing", "razorpay"],
        "search functionality": ["search", "filter"],
        "file upload": ["upload", "file", "document"],
        "notifications": ["notification", "alert"],
        "user profiles": ["profile", "account"],
        "analytics": ["analytics", "reports", "statistics"],
        "product management": ["product", "inventory", "catalog"],
        "booking system": ["booking", "appointment", "reservation"],
        "shopping cart": ["cart", "basket", "add to cart"],
        "order management": ["order", "delivery", "tracking"],
    }

    text = description.lower()
    features = [
        feature
        for feature, terms in keywords.items()
        if any(term in text for term in terms)
    ]
    return features or ["Responsive user interface", "Core application functionality"]


def create_project_name(description: str) -> str:
    words = re.findall(r"[a-zA-Z0-9]+", description)
    name = "-".join(words[:4]).lower()
    return name or "ai-generated-website"


def create_website_plan(request: WebsitePlanRequest) -> dict:
    frontend, backend, database = select_stack(request)
    features = extract_features(request.description)

    architecture = [
        f"Frontend: {frontend}",
        f"Backend: {backend}",
        f"Database: {database}",
        "REST API communication between frontend and backend",
        "Environment-based configuration for secrets",
        "Input validation and server-side authorization",
    ]

    if frontend == "HTML, CSS and JavaScript":
        architecture.append(
            "Browser-native frontend: semantic HTML, responsive CSS and vanilla JavaScript; "
            "no React, Streamlit or frontend build framework required"
        )
    elif frontend in {"React", "Next.js", "Vue", "Angular"}:
        architecture.append(
            "Component-based frontend with reusable UI components and framework tooling"
        )

    return {
        "project_name": create_project_name(request.description),
        "description": request.description,
        "mode": request.mode,
        "frontend": frontend,
        "backend": backend,
        "database": database,
        "features": features,
        "architecture": architecture,
        "generation_status": "planned",
    }
