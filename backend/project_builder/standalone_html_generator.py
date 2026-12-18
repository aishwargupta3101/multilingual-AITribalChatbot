"""Standalone single-file HTML website generator for Tribal AI.

Generates one self-contained index.html through Groq. The generated page uses
inline CSS and JavaScript and is intended to run directly in a browser.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from typing import Any
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl
from html import escape as html_escape, unescape as html_unescape

import httpx


class StandaloneHTMLGenerationError(RuntimeError):
    """Raised when standalone HTML generation fails, optionally retaining a draft."""

    def __init__(self, message: str, *, partial_html: str = "",
                 retry_after_seconds: float | None = None,
                 stage: str | None = None) -> None:
        super().__init__(message)
        self.partial_html = partial_html
        self.retry_after_seconds = retry_after_seconds
        self.stage = stage


class GroqRateLimitError(StandaloneHTMLGenerationError):
    """Raised when Groq rate limits a request and a safe retry is not possible."""


GROQ_API_BASE = os.getenv(
    "GROQ_API_BASE", "https://api.groq.com/openai/v1"
).rstrip("/")
GROQ_WEBSITE_MODEL = os.getenv(
    "GROQ_WEBSITE_MODEL", "openai/gpt-oss-120b"
)
GROQ_WEBSITE_TIMEOUT = float(os.getenv("GROQ_WEBSITE_TIMEOUT", "180"))
MAX_HTML_CHARS = int(os.getenv("WEBSITE_HTML_MAX_CHARS", "220000"))
# Groq's on-demand GPT-OSS 120B tier may have an 8K TPM ceiling. Keep the
# response reservation conservative and configurable so prompt + completion
# fit within the available minute budget more reliably.
# Keep the first request below the user's demonstrated 8K TPM ceiling.
# Continuations use a compact tail prompt and smaller output budget so the
# complete HTML can be assembled across multiple requests.
GROQ_WEBSITE_MAX_COMPLETION_TOKENS = max(
    1200, min(3800, int(os.getenv("GROQ_WEBSITE_MAX_COMPLETION_TOKENS", "3600")))
)
GROQ_WEBSITE_CONTINUATION_MAX_COMPLETION_TOKENS = max(
    500, min(1800, int(os.getenv("GROQ_WEBSITE_CONTINUATION_MAX_COMPLETION_TOKENS", "1500")))
)
# Preserve the original full-quality generation prompt and recover truncated
# HTML by continuing the same document in bounded, low-context chunks.
# Two continuations are enabled by default; set the environment variable to 0
# to restore strict one-request mode, or 1-4 to control the recovery budget.
GROQ_WEBSITE_MAX_CONTINUATIONS = max(
    0, min(4, int(os.getenv("GROQ_WEBSITE_MAX_CONTINUATIONS", "2")))
)
GROQ_WEBSITE_REPAIR_MAX_COMPLETION_TOKENS = max(
    500, min(1500, int(os.getenv("GROQ_WEBSITE_REPAIR_MAX_COMPLETION_TOKENS", "1200")))
)
# GPT-OSS spends part of its completion budget on reasoning. Low effort keeps
# the budget focused on producing HTML while retaining the model's reasoning ability.
GROQ_WEBSITE_REASONING_EFFORT = os.getenv(
    "GROQ_WEBSITE_REASONING_EFFORT", "low"
).strip().lower()
if GROQ_WEBSITE_REASONING_EFFORT not in {"low", "medium", "high"}:
    GROQ_WEBSITE_REASONING_EFFORT = "low"
GROQ_WEBSITE_EMPTY_CONTINUATION_RETRIES = max(
    0, min(2, int(os.getenv("GROQ_WEBSITE_EMPTY_CONTINUATION_RETRIES", "1")))
)
GROQ_RATE_LIMIT_MAX_RETRIES = max(
    0, min(3, int(os.getenv("GROQ_RATE_LIMIT_MAX_RETRIES", "2")))
)
MAX_REPAIR_SOURCE_CHARS = int(os.getenv("WEBSITE_HTML_REPAIR_MAX_CHARS", "18000"))
UNSPLASH_MAX_ASSETS = int(os.getenv("UNSPLASH_MAX_WEBSITE_ASSETS", "8"))
PROMPT_IMAGE_ASSET_LIMIT = 6
# A second full-document LLM repair is expensive and can re-break navigation.
# Keep it opt-in; deterministic fixes and audits run on every generation.
AUTO_REPAIR_HTML_WITH_LLM = os.getenv("WEBSITE_HTML_AUTO_REPAIR", "0").strip().lower() in {"1", "true", "yes", "on"}
logger = logging.getLogger(__name__)


def _get_api_key() -> str:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise StandaloneHTMLGenerationError(
            "GROQ_API_KEY is missing. Add it to the backend .env file."
        )
    return key


def _retry_after_seconds(response: httpx.Response, attempt: int) -> float | None:
    """Return the longest provider reset hint; never shorten a required wait."""
    from datetime import datetime, timezone
    from email.utils import parsedate_to_datetime

    candidates = [
        response.headers.get("retry-after", ""),
        response.headers.get("x-ratelimit-reset-tokens", ""),
        response.headers.get("x-ratelimit-reset-requests", ""),
    ]
    try:
        body = response.json()
        message = ((body.get("error") or {}).get("message") or "") if isinstance(body, dict) else ""
    except ValueError:
        message = response.text or ""
    match = re.search(
        r"try again in\s+(?:(\d+(?:\.\d+)?)\s*m)?\s*(?:(\d+(?:\.\d+)?)\s*s)?",
        message, flags=re.I,
    )
    if match and (match.group(1) or match.group(2)):
        candidates.append(str(float(match.group(1) or 0) * 60 + float(match.group(2) or 0)))

    parsed: list[float] = []
    for candidate in candidates:
        value = str(candidate or "").strip().lower()
        if not value:
            continue
        duration = re.fullmatch(r"(\d+(?:\.\d+)?)(ms|s|m)?", value)
        if duration:
            amount = float(duration.group(1))
            unit = duration.group(2) or "s"
            parsed.append(amount / 1000 if unit == "ms" else amount * 60 if unit == "m" else amount)
            continue
        try:
            reset_at = parsedate_to_datetime(str(candidate))
            if reset_at.tzinfo is None:
                reset_at = reset_at.replace(tzinfo=timezone.utc)
            parsed.append(max(0.0, (reset_at - datetime.now(timezone.utc)).total_seconds()))
        except (TypeError, ValueError, OverflowError):
            continue
    if not parsed:
        return None
    return max(1.0, max(parsed) + 0.5)


async def _post_groq_chat_completion(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    payload: dict[str, Any],
    *,
    stage: str,
) -> httpx.Response:
    """Retry a 429 only when its reported reset fits the configured wait budget."""
    url = f"{GROQ_API_BASE}/chat/completions"
    max_wait = max(0.0, float(os.getenv("GROQ_RATE_LIMIT_MAX_WAIT_SECONDS", "75")))
    for attempt in range(GROQ_RATE_LIMIT_MAX_RETRIES + 1):
        response = await client.post(url, headers=headers, json=payload, timeout=GROQ_WEBSITE_TIMEOUT)
        if response.status_code != 429:
            response.raise_for_status()
            return response
        delay = _retry_after_seconds(response, attempt)
        try:
            body = response.json()
            provider_message = ((body.get("error") or {}).get("message") or "") if isinstance(body, dict) else ""
        except ValueError:
            provider_message = response.text or ""
        provider_message = str(provider_message).strip()[:500]
        if delay is None or delay > max_wait or attempt >= GROQ_RATE_LIMIT_MAX_RETRIES:
            wait_text = f"{delay:.2f} seconds" if delay is not None else "not provided by the provider"
            raise GroqRateLimitError(
                f"Groq rate-limited {stage}. Required reset wait: {wait_text}. "
                f"Automatic retry limit: {max_wait:.0f} seconds. "
                f"Provider message: {provider_message or 'No message supplied.'}",
                retry_after_seconds=delay, stage=stage,
            )
        logger.warning(
            "Groq rate limit reached during %s (attempt %d/%d). Respecting provider reset; retrying in %.2f seconds.",
            stage, attempt + 1, GROQ_RATE_LIMIT_MAX_RETRIES + 1, delay,
        )
        await asyncio.sleep(delay)
    raise GroqRateLimitError(f"Groq rate limit prevented {stage}; retry after the provider reset.", stage=stage)



UNSPLASH_API_BASE = "https://api.unsplash.com"


def _image_search_queries(blueprint: dict[str, Any]) -> list[str]:
    """Build short, industry-neutral Unsplash queries from the project brief.

    The blueprint schema uses ``core_features`` (not just ``features``).
    We deliberately avoid concatenating every field: long natural-language
    searches often return zero Unsplash results even when short queries work.
    """
    stopwords = {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
        "in", "into", "is", "it", "of", "on", "or", "our", "the", "their",
        "this", "to", "with", "you", "your", "we", "website", "web", "site",
        "application", "app", "platform", "project", "page", "pages", "home",
        "homepage", "about", "contact", "landing", "section", "sections",
        "hero", "feature", "features", "professional", "beautiful", "best",
        "online", "based", "using", "make", "create", "build", "designed",
    }

    def values(value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, dict):
            value = list(value.values())
        if isinstance(value, (list, tuple, set)):
            result: list[str] = []
            for item in value:
                result.extend(values(item))
            return result
        text = str(value).replace("_", " ").replace("-", " ")
        # Preserve alphanumeric words while discarding punctuation and markup.
        return re.findall(r"[A-Za-z0-9][A-Za-z0-9']*", text)

    def words(*items: Any, limit: int = 5) -> list[str]:
        result: list[str] = []
        seen: set[str] = set()
        for item in items:
            for word in values(item):
                normalized = word.casefold()
                if normalized in stopwords or len(normalized) < 2 or normalized in seen:
                    continue
                seen.add(normalized)
                result.append(word.lower())
                if len(result) >= limit:
                    return result
        return result

    # Summary is usually the clearest description of what the website is about.
    subject = words(
        blueprint.get("summary"),
        blueprint.get("project_name"),
        blueprint.get("business_name"),
        limit=5,
    )
    if not subject:
        subject = words(
            blueprint.get("project_name"),
            blueprint.get("core_features") or blueprint.get("features"),
            limit=5,
        )
    if not subject:
        subject = ["creative", "professional"]

    visual = words(
        blueprint.get("visual_direction"),
        blueprint.get("design_style"),
        limit=3,
    )
    features = words(
        blueprint.get("core_features") or blueprint.get("features"),
        blueprint.get("page_sections"),
        limit=4,
    )

    candidates = [
        " ".join(subject),
        " ".join((visual + subject)[:5]),
        " ".join((subject[:3] + features)[:5]),
    ]

    result: list[str] = []
    seen_queries: set[str] = set()
    for query in candidates:
        query = " ".join(query.split()).strip()[:90]
        key = query.casefold()
        if query and key not in seen_queries:
            seen_queries.add(key)
            result.append(query)
    return result[:3]


_ROUTE_ALIASES = {
    "homepage": "home", "home page": "home",
    "about us": "about", "about page": "about", "our story": "about", "studio": "about",
    "work": "portfolio", "projects": "portfolio", "projects page": "portfolio", "portfolio page": "portfolio", "project gallery": "portfolio", "gallery": "portfolio",
    "service": "services", "services page": "services",
    "contact us": "contact", "contact page": "contact",
    "sign in": "login", "signin": "login", "log in": "login", "login page": "login", "sign in page": "login",
    "sign up": "register", "signup": "register", "registration": "register", "registration page": "register", "register page": "register", "sign up page": "register", "create account": "register",
}


def _route_slug(value: Any) -> str:
    """Convert a requested page label into a stable, safe client-side route."""
    label = " ".join(str(value or "").strip().lower().split())
    if label in _ROUTE_ALIASES:
        return _ROUTE_ALIASES[label]
    slug = re.sub(r"[^a-z0-9]+", "-", label).strip("-")
    return slug[:48]


def _required_route_slugs(
    blueprint: dict[str, Any], additional_instructions: str = ""
) -> list[str]:
    """Return distinct page routes requested by the blueprint or user instructions.

    A single index.html can still provide independent page views through hash routing.
    This helper ensures those routes are not silently collapsed into one long page.
    """
    raw_pages = blueprint.get("pages") or []
    if not isinstance(raw_pages, (list, tuple, set)):
        raw_pages = [raw_pages]
    routes: list[str] = []
    for item in raw_pages:
        if isinstance(item, dict):
            item = item.get("name") or item.get("title") or item.get("path") or ""
        slug = _route_slug(item)
        if slug and slug not in routes:
            routes.append(slug)

    instructions = (additional_instructions or "").casefold()
    # Add authentication views only when explicitly requested. They are never
    # inserted into unrelated brochure sites by default.
    auth_terms = {
        "login": ("login", "log in", "sign in", "signin"),
        "register": ("register", "registration", "sign up", "signup", "create account"),
    }
    for route, terms in auth_terms.items():
        if any(term in instructions for term in terms) and route not in routes:
            routes.append(route)

    return routes


def _with_unsplash_attribution(url: str) -> str:
    """Add the UTM parameters recommended by Unsplash without duplicating them."""
    if not url:
        return ""
    parsed = urlsplit(url)
    params = dict(parse_qsl(parsed.query, keep_blank_values=True))
    params.setdefault("utm_source", "tribal_ai")
    params.setdefault("utm_medium", "referral")
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(params), parsed.fragment))


async def _search_unsplash_assets(
    blueprint: dict[str, Any],
    client: httpx.AsyncClient,
) -> list[dict[str, str]]:
    """Fetch relevant, hotlinked Unsplash images and attribution metadata.

    Search failures are non-fatal so a temporary Unsplash outage never blocks
    website generation. They are logged with status/query context for debugging.
    """
    access_key = os.getenv("UNSPLASH_ACCESS_KEY", "").strip()
    if not access_key:
        logger.info("Unsplash search skipped: UNSPLASH_ACCESS_KEY is not configured")
        return []

    assets: list[dict[str, str]] = []
    seen: set[str] = set()
    headers = {"Authorization": f"Client-ID {access_key}"}
    queries = _image_search_queries(blueprint)

    for query in queries:
        try:
            response = await client.get(
                f"{UNSPLASH_API_BASE}/search/photos",
                params={
                    "query": query,
                    "per_page": 5,
                    "orientation": "landscape",
                    "content_filter": "high",
                    "order_by": "relevant",
                },
                headers=headers,
                timeout=20,
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "Unsplash search failed (HTTP %s) for query %r: %s",
                exc.response.status_code,
                query,
                exc.response.text[:300],
            )
            continue
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            logger.warning("Unsplash search failed for query %r: %s", query, type(exc).__name__)
            continue

        results = payload.get("results", []) if isinstance(payload, dict) else []
        if not isinstance(results, list):
            logger.warning("Unsplash returned an unexpected results shape for query %r", query)
            continue

        for photo in results:
            if not isinstance(photo, dict):
                continue
            urls = photo.get("urls") or {}
            user = photo.get("user") or {}
            links = photo.get("links") or {}
            image_url = urls.get("regular") or urls.get("small")
            photo_page = links.get("html")
            download_location = links.get("download_location")
            parsed_photo_page = urlsplit(str(photo_page or ""))
            parsed_download = urlsplit(str(download_location or ""))
            # Only accept HTTPS image URLs hosted by Unsplash; never pass arbitrary
            # API response URLs into the generated document.
            parsed_image = urlsplit(image_url or "")
            if (
                parsed_image.scheme != "https"
                or parsed_image.netloc not in {"images.unsplash.com", "plus.unsplash.com"}
                or parsed_photo_page.scheme != "https"
                or parsed_photo_page.netloc not in {"unsplash.com", "www.unsplash.com"}
                or parsed_download.scheme != "https"
                or parsed_download.netloc not in {"api.unsplash.com", "unsplash.com"}
                or image_url in seen
            ):
                continue

            seen.add(image_url)
            user_links = user.get("links") or {}
            photographer_url = _with_unsplash_attribution(user_links.get("html", ""))
            assets.append({
                "image_url": image_url,
                "alt": str(photo.get("alt_description") or photo.get("description") or query)[:240],
                "photographer": str(user.get("name") or "Unsplash photographer")[:120],
                "photographer_url": photographer_url,
                "photo_page": _with_unsplash_attribution(str(photo_page)),
                # Required by Unsplash when an image is actually used in the app.
                "download_location": str(download_location or ""),
                "source": "Unsplash",
                "query": query,
            })
            if len(assets) >= max(1, UNSPLASH_MAX_ASSETS):
                logger.info("Unsplash supplied %d image assets", len(assets))
                return assets

    logger.info("Unsplash supplied %d image assets across %d queries", len(assets), len(queries))
    return assets


async def _trigger_unsplash_downloads(
    image_assets: list[dict[str, str]],
    html: str,
    client: httpx.AsyncClient,
) -> int:
    """Track only Unsplash images that were actually embedded in the HTML."""
    used = 0
    seen_locations: set[str] = set()
    headers = {"Authorization": f"Client-ID {os.getenv('UNSPLASH_ACCESS_KEY', '').strip()}"}
    if headers["Authorization"] == "Client-ID ":
        return 0

    decoded_html = html_unescape(html)
    for asset in image_assets:
        image_url = asset.get("image_url", "")
        download_location = asset.get("download_location", "")
        if not image_url or image_url not in decoded_html or not download_location:
            continue
        if download_location in seen_locations:
            continue
        seen_locations.add(download_location)
        try:
            response = await client.get(download_location, headers=headers, timeout=10)
            response.raise_for_status()
            used += 1
        except httpx.HTTPError as exc:
            logger.warning("Unsplash download tracking failed: %s", type(exc).__name__)
    return used


def _repair_known_html_defects(html: str) -> str:
    '''Repair recurring model markup/JS slips without another LLM request.'''
    # Common malformed form IDs emitted by code models.
    html = re.sub(
        r'\bid\s*=\s*""\s*([A-Za-z][A-Za-z0-9_-]*)"',
        lambda match: f'id="{match.group(1)}"',
        html,
        flags=re.I,
    )
    html = html.replace("fadeElsfadeEls.forEach", "fadeEls.forEach")
    html = html.replace('class="btn add-to<button class="btn add-to-cart"', 'class="btn add-to-cart"')
    html = html.replace("getElementById('cart-list')", "getElementById('cart-items')")
    html = html.replace('getElementById("cart-list")', 'getElementById("cart-items")')
    html = html.replace("getElementById('checkout-success')", "getElementById('order-success')")
    html = html.replace('getElementById("checkout-success")', 'getElementById("order-success")')
    # Restore missing legacy demo feedback/checkout targets when the related
    # script expects them. Keep these explicitly demo-only.
    if "checkout-btn" in html and 'id="checkout-btn"' not in html:
        form_pos = html.find('id="checkout-form"')
        button_pos = html.find("<button", form_pos) if form_pos >= 0 else -1
        if button_pos >= 0:
            html = html[:button_pos] + '<button id="checkout-btn"' + html[button_pos + len("<button"):]
    for form_id, message_id in (("login-form", "login-success"), ("register-form", "register-success")):
        if message_id in html and f'id="{message_id}"' not in html:
            form_pos = html.find(f'id="{form_id}"')
            form_end = html.find("</form>", form_pos) if form_pos >= 0 else -1
            if form_end >= 0:
                message = f'<p id="{message_id}" class="tribal-demo-message" aria-live="polite"></p>'
                html = html[:form_end] + message + html[form_end:]
    # Remove prompt text accidentally copied into a visible paragraph.
    prompt_markers = ("Design Requirements", "Additional coding instructions (optional)", "OUTPUT CONTRACT — NON-NEGOTIABLE", "CREATIVE DIRECTION — MAKE IT LOOK LIKE")
    for prompt_marker in prompt_markers:
        prompt_pos = html.casefold().find(prompt_marker.casefold())
        if prompt_pos < 0:
            continue
        paragraph_start = html.rfind("<p", 0, prompt_pos)
        paragraph_open_end = html.find(">", paragraph_start) if paragraph_start >= 0 else -1
        paragraph_end = html.find("</p>", prompt_pos)
        if paragraph_start >= 0 and paragraph_open_end >= 0 and paragraph_end >= 0:
            html = html[:paragraph_open_end + 1] + "Explore the information and services available across the website." + html[paragraph_end:]
    # Some model responses incorrectly JSON-escape JS template literals. In a
    # script tag, \` and \${ are invalid or suppress interpolation; restore them.
    def repair_script(match: re.Match[str]) -> str:
        opening, body, closing = match.group(1), match.group(2), match.group(3)
        script_type = re.search(r"\btype\s*=\s*['\"]([^'\"]+)", opening, flags=re.I)
        if script_type and script_type.group(1).lower() not in {"text/javascript", "application/javascript", "module"}:
            return match.group(0)
        body = body.replace(r"\`", "`").replace(r"\${", "${")
        return opening + body + closing
    html = re.sub(r"(<script\b[^>]*>)(.*?)(</script\s*>)", repair_script, html, flags=re.I | re.S)
    # Repair a known truncated localStorage getter typo seen in generated auth demos.
    html = re.sub(
        r"return\s+JSON\.parse\(\s*localStorage\.getItem\(\s*['\"]archireturn.*?;",
        'return null; // Demo auth is not persisted in the standalone frontend.',
        html,
        flags=re.I | re.S,
    )
    # Remove the legacy router block emitted by some models inside the main
    # application script. Keep the surrounding product/cart/application logic.
    # The shared Tribal router is installed centrally by _normalize_mult_page_navigation.
    def remove_legacy_router(match: re.Match[str]) -> str:
        opening, body, closing = match.group(1), match.group(2), match.group(3)
        has_competing_router = (
            re.search(r"function\s+showPage\s*\(", body, flags=re.I)
            and re.search(r"addEventListener\s*\(\s*['\"]hashchange['\"]", body, flags=re.I)
            and re.search(r"navLinks\.forEach", body, flags=re.I)
        )
        if has_competing_router:
            cleaned, count = re.subn(
                r"(?ms)^\s*//\s*Simple client.{0,10}side router\b.*?(?=^\s*//\s*Demo product data\b)",
                "",
                body,
                count=1,
            )
            if count:
                logger.info("Removed a competing model-generated website router")
                body = cleaned
        return opening + body + closing

    html = re.sub(
        r"(<script\b[^>]*>)(.*?)(</script\s*>)",
        remove_legacy_router,
        html,
        flags=re.I | re.S,
    )
    # Drop duplicate copies of our own previous route styles/scripts before reinstalling.
    html = re.sub(
        r"\s*<style\b[^>]*id=['\"]tribal-ai-route-visibility['\"][^>]*>.*?</style\s*>",
        "", html, flags=re.I | re.S,
    )
    html = re.sub(
        r"\s*<script\b[^>]*id=['\"]tribal-ai-navigation-router['\"][^>]*>.*?</script\s*>",
        "", html, flags=re.I | re.S,
    )
    return html


def _fallback_route_view(
    route: str,
    blueprint: dict[str, Any] | None = None,
    image_assets: list[dict[str, str]] | None = None,
) -> str:
    '''Create a useful, branded fallback view when the model omitted a requested page.'''
    bp = blueprint or {}
    project = html_escape(str(bp.get("project_name") or "Our Studio")[:100])
    summary = html_escape(str(bp.get("summary") or "Thoughtful solutions designed around your needs.")[:500])
    audience_value = bp.get("target_users") or []
    if not isinstance(audience_value, (list, tuple)):
        audience_value = [audience_value]
    audience = html_escape(", ".join(str(x) for x in audience_value[:4]) or "Our clients")
    features_value = bp.get("core_features") or bp.get("features") or []
    if not isinstance(features_value, (list, tuple)):
        features_value = [features_value]
    features = [html_escape(str(x)[:100]) for x in features_value if str(x).strip()][:6]
    if not features:
        features = ["Discovery and planning", "Thoughtful design", "Delivery and support"]
    title_map = {
        "home": "Welcome",
        "about": f"About {project}",
        "portfolio": "Selected Work",
        "services": "What We Do",
        "contact": "Start a Conversation",
        "login": "Welcome Back",
        "register": "Create Your Account",
        "user-dashboard": "Your Workspace",
    }
    intro_map = {
        "home": summary,
        "about": f"{project} brings together a clear point of view, careful planning and a practical understanding of {audience.lower()}.",
        "portfolio": f"Explore the ideas, projects and outcomes that reflect the approach behind {project}.",
        "services": f"A considered set of services shaped around the goals described for {project}.",
        "contact": f"Tell us a little about your goals. The team at {project} can use these details to understand your request.",
        "login": "This is a frontend demonstration. Connect a secure authentication API before using real accounts.",
        "register": "Create a demo profile view. Real account creation requires a secure backend and database.",
        "user-dashboard": "A sample workspace layout. Connect your application backend to show private, user-specific records.",
    }
    title = title_map.get(route, route.replace("-", " ").title())
    intro = html_escape(intro_map.get(route, summary))
    cards = "".join(
        f'<article class="tribal-fallback-card"><span class="tribal-fallback-number">0{i+1:02d}</span><h3>{feature}</h3><p>Planned around your brief, audience and practical requirements.</p></article>'
        for i, feature in enumerate(features[:4])
    )
    visual = ""
    assets = (image_assets or [])[:3]
    if route == "portfolio" and assets:
        visual = '<div class="tribal-fallback-gallery">' + "".join(
            '<figure><img loading="lazy" src="' + html_escape(a.get("image_url", ""), quote=True) + '" alt="' + html_escape(a.get("alt", "Project image"), quote=True) + '"><figcaption>'
            + (('<a href="' + html_escape(a.get("photo_page", ""), quote=True) + '" target="_blank" rel="noopener">Photo by ' + html_escape(a.get("photographer", "Unsplash photographer")) + ' on Unsplash</a>') if a.get("photo_page") else "")
            + '</figcaption></figure>' for a in assets
        ) + '</div>'
    if route in {"login", "register"}:
        if route == "login":
            form = '''<form class="tribal-demo-auth" data-demo-auth="login"><label>Email<input type="email" name="email" autocomplete="email" required></label><label>Password<input type="password" name="password" autocomplete="current-password" required></label><button type="submit">Continue</button><p class="tribal-demo-message" aria-live="polite"></p><p class="tribal-demo-note">Demo only — real authentication is not connected.</p></form>'''
        else:
            form = '''<form class="tribal-demo-auth" data-demo-auth="register"><label>Full name<input type="text" name="name" autocomplete="name" required></label><label>Email<input type="email" name="email" autocomplete="email" required></label><label>Password<input type="password" name="password" autocomplete="new-password" minlength="8" required></label><label>Confirm password<input type="password" name="confirm_password" autocomplete="new-password" minlength="8" required></label><button type="submit">Create demo profile</button><p class="tribal-demo-message" aria-live="polite"></p><p class="tribal-demo-note">Demo only — no password is stored or sent.</p></form>'''
        body = form
    elif route == "contact":
        body = '''<form class="tribal-demo-contact" data-demo-contact><label>Your name<input name="name" autocomplete="name" required></label><label>Email<input type="email" name="email" autocomplete="email" required></label><label>How can we help?<textarea name="message" rows="5" required></textarea></label><button type="submit">Send enquiry</button><p class="tribal-demo-message" aria-live="polite"></p><p class="tribal-demo-note">Demo form — connect an enquiry API to deliver messages.</p></form>'''
    else:
        body = f'<div class="tribal-fallback-grid">{cards}</div>{visual}'
    return (
        f'<section data-page="{html_escape(route, quote=True)}" class="tribal-fallback-page">'
        f'<div class="tribal-fallback-hero"><p class="tribal-fallback-eyebrow">{project} · {audience}</p>'
        f'<h1>{html_escape(title)}</h1><p>{intro}</p></div>{body}'
        f'<div class="tribal-fallback-cta"><h2>Make the next step clear.</h2><p>{summary}</p>'
        f'<a href="#/contact" data-route="contact">Get in touch</a></div></section>'
    )


def _ensure_registration_confirmation(html: str) -> str:
    '''Ensure a register form has a confirm-password field; never store credentials.'''
    def patch_form(match: re.Match[str]) -> str:
        form = match.group(0)
        if re.search(r"name\s*=\s*['\"](?:confirm[_-]?password|password[_-]?confirm)['\"]|id\s*=\s*['\"][^'\"]*(?:confirm|repeat)[^'\"]*['\"]", form, flags=re.I):
            return form
        field = (
            '<label class="tribal-confirm-password">Confirm password'
            '<input type="password" name="confirm_password" id="tribal-confirm-password" '
            'autocomplete="new-password" minlength="8" required></label>'
        )
        return re.sub(r"</form\s*>", field + "</form>", form, count=1, flags=re.I)

    # Prefer the form explicitly named register-form; also support forms inside data-page=register.
    pattern = re.compile(r"<form\b(?=[^>]*(?:id|name)=['\"]register-form['\"])[^>]*>.*?</form\s*>", re.I | re.S)
    if pattern.search(html):
        return pattern.sub(patch_form, html, count=1)
    register_view = re.search(r"<(section|div|main|article)\b(?=[^>]*data-page=['\"]register['\"])[^>]*>.*?</\1\s*>", html, flags=re.I | re.S)
    if register_view:
        view = register_view.group(0)
        form_match = re.search(r"<form\b[^>]*>.*?</form\s*>", view, flags=re.I | re.S)
        if form_match:
            patched_form = patch_form(form_match)
            view = view[:form_match.start()] + patched_form + view[form_match.end():]
            html = html[:register_view.start()] + view + html[register_view.end():]
    return html


def _normalize_mult_page_navigation(
    html: str,
    required_routes: list[str] | None = None,
    blueprint: dict[str, Any] | None = None,
    image_assets: list[dict[str, str]] | None = None,
) -> str:
    '''Canonicalize page views/links and install exactly one deterministic router.

    The model supplies page content and `data-page` view markers. This function
    owns navigation JavaScript, so there are no competing generated routers.
    '''
    html = _repair_known_html_defects(html)
    required = list(dict.fromkeys(_route_slug(x) for x in (required_routes or []) if _route_slug(x)))
    if len(required) < 2:
        return html

    tag_pattern = re.compile(r"<(a|button)\b[^>]*>", flags=re.I | re.S)

    def read_attr(tag: str, name: str) -> str:
        m = re.search(rf"\b{re.escape(name)}\s*=\s*(['\"])(.*?)\1", tag, flags=re.I | re.S)
        return m.group(2).strip() if m else ""

    def route_from_value(value: str) -> str:
        value = (value or "").strip()
        if not value:
            return ""
        if value.startswith("#"):
            value = value[1:].lstrip("/")
        elif value.startswith("/"):
            value = value.lstrip("/")
        value = value.split("?", 1)[0].split("/", 1)[0]
        return _route_slug(value)

    # Find existing page roots and canonicalize all supported view markers to data-page.
    all_routes = set(required)
    view_pattern = re.compile(r"<(section|div|main|article)\b[^>]*>", flags=re.I | re.S)
    view_routes: set[str] = set()

    def canonical_view(match: re.Match[str]) -> str:
        tag = match.group(0)
        raw = ""
        for attr in ("data-page", "data-route-view", "data-view"):
            raw = read_attr(tag, attr)
            if raw:
                break
        if not raw:
            id_match = re.search(r"\bid\s*=\s*(['\"])page-([^'\"]+)\1", tag, flags=re.I)
            raw = id_match.group(2) if id_match else ""
        slug = _route_slug(raw) if raw else ""
        if not slug:
            return tag
        view_routes.add(slug)
        all_routes.add(slug)
        # Remove duplicate legacy view markers and set one canonical data-page.
        for attr in ("data-route-view", "data-view"):
            tag = re.sub(rf"\s+{attr}(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+))?", "", tag, flags=re.I)
        if re.search(r"\bdata-page\s*=", tag, flags=re.I):
            tag = re.sub(r"\bdata-page\s*=\s*(['\"]).*?\1", f'data-page="{slug}"', tag, count=1, flags=re.I | re.S)
        else:
            tag = re.sub(r">$", f' data-page="{slug}">', tag)
        return tag

    html = view_pattern.sub(canonical_view, html)
    all_routes.update(view_routes)

    # Missing requested views are created locally; this is cheaper and safer than
    # asking Groq to rewrite the entire HTML document a second time.
    missing_views = [route for route in required if route not in view_routes]
    if missing_views:
        fallback_markup = "".join(_fallback_route_view(route, blueprint, image_assets) for route in missing_views)
        if re.search(r"</main\s*>", html, flags=re.I):
            html = re.sub(r"</main\s*>", fallback_markup + "</main>", html, count=1, flags=re.I)
        elif re.search(r"</body\s*>", html, flags=re.I):
            html = re.sub(r"</body\s*>", fallback_markup + "</body>", html, count=1, flags=re.I)
        else:
            html += fallback_markup
        all_routes.update(missing_views)

    # If Home was required but the model used a differently labelled view, normalize aliases.
    # Canonicalize every navigational link (including legacy marker names).
    def canonical_link(match: re.Match[str]) -> str:
        tag = match.group(0)
        href = read_attr(tag, "href")
        candidates = [
            read_attr(tag, "data-route"),
            read_attr(tag, "data-nav"),
            read_attr(tag, "data-link"),
            read_attr(tag, "data-navigate"),
            read_attr(tag, "data-page-link"),
            href,
        ]
        route = ""
        for candidate in candidates:
            candidate_route = route_from_value(candidate)
            if candidate_route in all_routes:
                route = candidate_route
                break
        if not route:
            return tag
        # Remove all competing route attributes, then use data-route only.
        for attr in ("data-route", "data-nav", "data-link", "data-navigate", "data-page-link"):
            tag = re.sub(
                rf"\s+{attr}(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+))?",
                "", tag, flags=re.I | re.S,
            )
        tag = re.sub(r">$", f' data-route="{route}">', tag)
        if re.match(r"<a\b", tag, flags=re.I):
            if re.search(r"\bhref\s*=", tag, flags=re.I):
                tag = re.sub(r"\bhref\s*=\s*(['\"]).*?\1", f'href="#/{route}"', tag, count=1, flags=re.I | re.S)
            else:
                tag = re.sub(r">$", f' href="#/{route}">', tag)
            # Keep route links inside the page; never target the parent app/window.
            tag = re.sub(r"\s+target\s*=\s*(['\"])_top\1", "", tag, flags=re.I)
        else:
            if not re.search(r"\btype\s*=", tag, flags=re.I):
                tag = re.sub(r">$", ' type="button">', tag)
        return tag

    html = tag_pattern.sub(canonical_link, html)

    # Ensure all required routes are reachable from the main navigation.
    present = {read_attr(m.group(0), "data-route") for m in tag_pattern.finditer(html)}
    missing_nav = [route for route in required if route not in present]
    if missing_nav:
        labels = {
            "home": "Home", "about": "About", "portfolio": "Portfolio",
            "services": "Services", "contact": "Contact", "login": "Login",
            "register": "Register", "user-dashboard": "Dashboard",
        }
        items = "".join(
            f'<li><a href="#/{route}" data-route="{route}">{html_escape(labels.get(route, route.replace("-", " ").title()))}</a></li>'
            for route in missing_nav
        )
        nav_match = re.search(r"<nav\b[^>]*>.*?</nav\s*>", html, flags=re.I | re.S)
        if nav_match:
            nav = nav_match.group(0)
            if re.search(r"</ul\s*>", nav, flags=re.I):
                nav = re.sub(r"</ul\s*>", items + "</ul>", nav, count=1, flags=re.I)
            else:
                nav = re.sub(r"</nav\s*>", items + "</nav>", nav, count=1, flags=re.I)
            html = html[:nav_match.start()] + nav + html[nav_match.end():]
        else:
            nav = '<nav class="tribal-ai-route-nav" aria-label="Website pages"><ul>' + items + '</ul></nav>'
            html = re.sub(r"(<body\b[^>]*>)", lambda m: m.group(1) + nav, html, count=1, flags=re.I)

    # Ensure registration has a confirmation field if that route was requested.
    if "register" in required:
        html = _ensure_registration_confirmation(html)

    default_route = "home" if "home" in all_routes else (required[0] if required else sorted(all_routes)[0])
    route_json = json.dumps(sorted(all_routes), ensure_ascii=True)
    router_script = f'''<script id="tribal-ai-navigation-router">
(function(){{
  "use strict";
  var routes = new Set({route_json});
  var defaultRoute = {json.dumps(default_route)};
  var renderQueued = false;
  function slug(value){{
    var raw = String(value || "").trim().toLowerCase();
    raw = raw.replace(/^#/, "").replace(/^\\/+/, "").split(/[/?]/)[0];
    return raw.replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  }}
  function routeFromLocation(){{
    var route = slug(window.location.hash);
    return routes.has(route) ? route : defaultRoute;
  }}
  function viewSlug(view){{
    return slug(view.getAttribute("data-page") || view.getAttribute("data-route-view") || view.getAttribute("data-view") || "");
  }}
  function closeMenus(){{
    document.querySelectorAll(".menu-toggle, .nav-toggle, [data-menu-toggle]").forEach(function(toggle){{toggle.setAttribute("aria-expanded","false");}});
    document.querySelectorAll("nav ul.show, .nav-menu.show, .mobile-nav.show, [data-mobile-menu].show").forEach(function(menu){{menu.classList.remove("show");}});
  }}
  function refreshReveal(view){{
    if (!view) return;
    var items = view.querySelectorAll(".reveal, .fade-in, .fade-up, [data-reveal]");
    if (!items.length) return;
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches){{
      items.forEach(function(item){{item.classList.add("visible");}}); return;
    }}
    if (!("IntersectionObserver" in window)){{items.forEach(function(item){{item.classList.add("visible");}}); return;}}
    var observer = new IntersectionObserver(function(entries, obs){{
      entries.forEach(function(entry){{if(entry.isIntersecting){{entry.target.classList.add("visible");obs.unobserve(entry.target);}}}});
    }},{{threshold:0.08}});
    items.forEach(function(item){{item.classList.remove("visible");observer.observe(item);}});
  }}
  function renderPage(){{
    var route = routeFromLocation();
    var views = Array.prototype.slice.call(document.querySelectorAll("[data-page], [data-route-view], [data-view]"));
    var activeView = null;
    views.forEach(function(view){{
      var active = viewSlug(view) === route;
      view.hidden = !active;
      view.classList.toggle("tribal-route-active", active);
      view.classList.toggle("active", active);
      if(active){{
        activeView = view;
        view.style.setProperty("display","block","important");
        view.setAttribute("aria-hidden","false");
      }} else {{
        view.style.setProperty("display","none","important");
        view.setAttribute("aria-hidden","true");
      }}
    }});
    document.querySelectorAll("[data-route]").forEach(function(link){{
      var active = slug(link.getAttribute("data-route")) === route;
      link.classList.toggle("active",active);
      if(active) link.setAttribute("aria-current","page"); else link.removeAttribute("aria-current");
    }});
    closeMenus();
    if(activeView){{
      window.scrollTo(0,0);
      activeView.classList.remove("tribal-page-enter");
      void activeView.offsetWidth;
      activeView.classList.add("tribal-page-enter");
      refreshReveal(activeView);
    }}
    document.documentElement.setAttribute("data-current-route",route);
    document.dispatchEvent(new CustomEvent("tribal:routechange",{{detail:{{route:route}}}}));
  }}
  function queueRender(){{
    if(renderQueued) return;
    renderQueued = true;
    window.requestAnimationFrame(function(){{renderQueued=false;renderPage();}});
  }}
  function navigate(value){{
    var route = slug(value);
    if(!routes.has(route)) return false;
    var hash = "#/" + route;
    if(window.location.hash !== hash) window.location.hash = hash;
    // Render synchronously as well as on hashchange. Embedded preview iframes
    // occasionally defer or suppress the hash event during Streamlit rerenders.
    renderPage();
    window.requestAnimationFrame(renderPage);
    return false;
  }}
  function onClick(event){{
    var target = event.target && event.target.nodeType === 3 ? event.target.parentElement : event.target;
    if(!target || !target.closest) return;
    var toggle = target.closest(".menu-toggle, .nav-toggle, [data-menu-toggle]");
    if(toggle){{
      event.preventDefault(); event.stopPropagation();
      var nav = toggle.closest("nav") || document.querySelector("header nav") || document.querySelector("nav");
      var controlled = toggle.getAttribute("aria-controls");
      var menu = controlled ? document.getElementById(controlled) : (nav && nav.querySelector("ul, .nav-menu, .mobile-nav"));
      if(menu){{var open=toggle.getAttribute("aria-expanded")!=="true";menu.classList.toggle("show",open);toggle.setAttribute("aria-expanded",open?"true":"false");}}
      return;
    }}
    var link = target.closest("[data-route], [data-nav], [data-link], [data-navigate], [data-page-link], a[href^='#/'], a[href^='#']");
    if(!link) return;
    var route = "";
    ["data-route","data-nav","data-link","data-navigate","data-page-link","href"].some(function(attr){{
      var value = link.getAttribute(attr); if(!value) return false;
      var candidate = slug(value);
      if(routes.has(candidate)){{route=candidate;return true;}}
      return false;
    }});
    if(!route || !routes.has(route)) return;
    event.preventDefault(); event.stopPropagation();
    if(event.stopImmediatePropagation) event.stopImmediatePropagation();
    navigate(route);
  }}
  window.TribalWebsiteRouter = {{navigate:navigate,render:renderPage}};
  window.router = window.router || {{}}; window.router.navigate = navigate;
  window.addEventListener("click",onClick,true);
  window.addEventListener("hashchange",queueRender);
  window.addEventListener("popstate",queueRender);
  window.addEventListener("pageshow",queueRender);
  document.addEventListener("DOMContentLoaded",renderPage,{{once:true}});
  if(document.readyState === "interactive" || document.readyState === "complete") queueRender();
  // Keep standalone demo forms honest: validate locally but never store/send credentials.
  document.addEventListener("submit",function(event){{
    var form = event.target;
    if(!form || !form.matches) return;
    var auth = form.matches("[data-demo-auth], #login-form, #register-form");
    var contact = form.matches("[data-demo-contact], #contact-form");
    if(!auth && !contact) return;
    event.preventDefault(); event.stopPropagation();
    if(event.stopImmediatePropagation) event.stopImmediatePropagation();
    var type = form.getAttribute("data-demo-auth") || (form.id === "register-form" ? "register" : form.id === "login-form" ? "login" : "contact");
    var message = form.querySelector(".tribal-demo-message, [aria-live='polite'], #login-msg, #register-msg, #contact-success");
    if(type === "register"){{
      var p = form.querySelector("[name='password'], #reg-pass, #register-password");
      var c = form.querySelector("[name='confirm_password'], [name='confirm-password'], #tribal-confirm-password");
      if(p && c && p.value !== c.value){{if(message){{message.textContent="Passwords do not match.";message.style.display="block";}} return;}}
      if(message){{message.textContent="Demo form validated. Connect secure backend authentication to create a real account.";message.style.display="block";}}
    }} else if(type === "login"){{
      if(message){{message.textContent="Demo only. No account has been authenticated. Connect your secure login API.";message.style.display="block";}}
    }} else {{
      if(message){{message.textContent="Demo only. Connect an enquiry API to deliver this message.";message.style.display="block";}}
    }}
  }},true);
  renderPage();
}})();
</script>'''

    # Keep exactly one route style and one router. Put router immediately after <body>
    # so its capture-phase handler is registered before generated page scripts run.
    route_style = '''<style id="tribal-ai-route-visibility">
[data-page], [data-route-view], [data-view] { display:none !important; }
[data-page].tribal-route-active, [data-route-view].tribal-route-active, [data-view].tribal-route-active { display:block !important; visibility:visible !important; opacity:1; }
[data-page].tribal-route-active > section:not([data-page]):not([data-route-view]):not([data-view]) { display:block !important; }
.tribal-page-enter { animation:tribalPageEnter .32s ease both; }
@keyframes tribalPageEnter { from { opacity:.35; transform:translateY(8px); } to { opacity:1; transform:translateY(0); } }
.tribal-fallback-page { max-width:1180px; margin:0 auto; padding:clamp(24px,5vw,64px) clamp(18px,4vw,48px); }
.tribal-fallback-hero { padding:clamp(28px,5vw,64px); margin-bottom:28px; border-radius:24px; background:linear-gradient(135deg,#142b25,#345b4d 62%,#c2a66d); color:#fff; }
.tribal-fallback-hero h1,.tribal-fallback-hero p { color:#fff; max-width:820px; }
.tribal-fallback-hero h1 { font-size:clamp(2rem,5vw,4rem); line-height:1.08; margin:.35em 0; }
.tribal-fallback-eyebrow { text-transform:uppercase; letter-spacing:.16em; font-size:.75rem; opacity:.85; }
.tribal-fallback-grid,.tribal-fallback-gallery { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:18px; margin:24px 0; }
.tribal-fallback-card { padding:24px; border:1px solid #dfdfd8; border-radius:18px; background:#fff; box-shadow:0 10px 28px rgba(0,0,0,.05); }
.tribal-fallback-number { color:#9e8350; font-size:.75rem; letter-spacing:.12em; }
.tribal-fallback-card h3 { margin:.8em 0 .4em; }
.tribal-fallback-gallery img { width:100%; aspect-ratio:4/3; object-fit:cover; border-radius:14px; }
.tribal-fallback-gallery figcaption { font-size:.75rem; margin-top:6px; }
.tribal-fallback-cta { margin-top:28px; padding:24px; border-radius:18px; background:#eff3ed; }
.tribal-fallback-cta a { display:inline-block; margin-top:12px; padding:11px 18px; border-radius:999px; background:#204e3a; color:#fff; }
.tribal-demo-auth,.tribal-demo-contact { max-width:520px; margin:24px auto; display:grid; gap:14px; }
.tribal-demo-auth label,.tribal-demo-contact label { display:grid; gap:6px; font-weight:600; }
.tribal-demo-auth input,.tribal-demo-contact input,.tribal-demo-contact textarea { width:100%; padding:12px; border:1px solid #ccd4cc; border-radius:10px; font:inherit; }
.tribal-demo-message { min-height:1.4em; color:#245b3b; }
.tribal-demo-note { font-size:.82rem; color:#6b756d; }
@media(max-width:700px) { .tribal-fallback-hero { border-radius:16px; } }
@media(prefers-reduced-motion:reduce) { .tribal-page-enter { animation:none !important; } }
</style>'''
    html = re.sub(
        r"\s*<style\b[^>]*id=['\"]tribal-ai-route-visibility['\"][^>]*>.*?</style\s*>",
        "", html, flags=re.I | re.S,
    )
    html = re.sub(
        r"\s*<script\b[^>]*id=['\"]tribal-ai-navigation-router['\"][^>]*>.*?</script\s*>",
        "", html, flags=re.I | re.S,
    )
    if re.search(r"</head\s*>", html, flags=re.I):
        html = re.sub(r"</head\s*>", route_style + "</head>", html, count=1, flags=re.I)
    else:
        html = route_style + html
    if re.search(r"<body\b[^>]*>", html, flags=re.I):
        html = re.sub(r"(<body\b[^>]*>)", lambda m: m.group(1) + router_script, html, count=1, flags=re.I)
    else:
        html = router_script + html
    return html

def _contains_raw_prompt_leak(html: str, user_instructions: str = "") -> bool:
    """Detect copied prompt scaffolding in visible page copy without flagging normal prose."""
    # Audit rendered text only. Prompt-like strings inside JS/CSS/comments are not
    # customer-facing copy and should not cause a false rejection.
    visible = re.sub(r"<!--.*?-->|<script\b[^>]*>.*?</script\s*>|<style\b[^>]*>.*?</style\s*>", " ", html, flags=re.I | re.S)
    visible = html_unescape(re.sub(r"<[^>]+>", " ", visible))
    visible = re.sub(r"\s+", " ", visible).casefold()
    prompt_markers = (
        "design requirements:", "additional coding instructions (optional)",
        "output contract — non-negotiable", "creative direction — make it look like",
        "functional integrity — required", "required fixes:",
        "return exactly one complete index.html",
    )
    if any(marker in visible for marker in prompt_markers):
        return True

    # Catch distinctive user-provided instruction sentences copied verbatim.
    # Ignore short/generic phrases that can naturally occur in website copy.
    instruction = re.sub(r"\s+", " ", html_unescape(user_instructions or "")).strip().casefold()
    if len(instruction) >= 60:
        candidates = [part.strip(" .;:-") for part in re.split(r"[.!?\n]+", instruction)]
        for phrase in candidates:
            if len(phrase) >= 60 and phrase in visible:
                return True
    return False


def _static_quality_audit(
    html: str,
    image_assets: list[dict[str, str]] | None = None,
    required_routes: list[str] | None = None,
    user_instructions: str = "",
) -> list[str]:
    """Run deterministic checks for content, accessibility, responsiveness and visuals."""
    issues: list[str] = []
    scripts_for_audit = "\n".join(re.findall(r"<script\b[^>]*>(.*?)</script\s*>", html, flags=re.I | re.S))
    declared_ids = set(re.findall(r'id="([^"]+)"', html, flags=re.I) + re.findall(r"id='([^']+)'", html, flags=re.I))
    referenced_ids = set(re.findall(r'getElementById\("([^"]+)"\)', scripts_for_audit, flags=re.I) + re.findall(r"getElementById\('([^']+)'\)", scripts_for_audit, flags=re.I))
    missing_ids = sorted(referenced_ids - declared_ids)
    if missing_ids:
        issues.append("Fix JavaScript-to-DOM ID mismatches. Missing IDs: " + ", ".join(missing_ids))
    if re.search(r"<button\b[^>]*>\s*<button\b", html, flags=re.I):
        issues.append("Repair malformed nested button markup.")
    if _contains_raw_prompt_leak(html, user_instructions):
        issues.append("Remove raw user-prompt text from generated page content.")
    images = re.findall(r"<img\b[^>]*>", html, flags=re.I)
    svg_count = len(re.findall(r"<svg\b", html, flags=re.I))
    css_visual_count = len(re.findall(r"background-image\s*:", html, flags=re.I))
    if len(images) + min(svg_count, 2) + min(css_visual_count, 2) < 3:
        issues.append(
            "Add at least 3 meaningful visual moments using supplied photos, inline SVG, or intentional CSS compositions."
        )
    if images and any(not re.search(r"\balt\s*=", tag, flags=re.I) for tag in images):
        issues.append("Every img element must have a useful, descriptive alt attribute.")
    if re.search(r"no image|image coming soon|placeholder image|lorem ipsum|\bTODO\b", html, flags=re.I):
        issues.append("Remove all image placeholders, lorem ipsum and TODO text.")
    if len(re.findall(r"<section\b", html, flags=re.I)) < 3:
        issues.append("Create at least 3 meaningful content sections appropriate to this project.")
    if not re.search(r"<meta\s+name=[\"']viewport[\"']", html, flags=re.I):
        issues.append("Add a mobile viewport meta tag.")
    if not re.search(r"@media[^{}]*\b(?:max|min)-width\b", html, flags=re.I):
        issues.append("Add real mobile/tablet CSS breakpoints using max-width or min-width, not only reduced-motion rules.")
    if not re.search(r"prefers-reduced-motion", html, flags=re.I):
        issues.append("Respect prefers-reduced-motion in the animation CSS.")
    if not re.search(r"IntersectionObserver|classList\.add|scroll", html, flags=re.I):
        issues.append("Add restrained reveal-on-scroll or equivalent purposeful motion.")
    if len(html) < 6500:
        issues.append("The page is too short to feel like a complete, professionally designed website.")
    if len(re.findall(r"<button\b", html, flags=re.I)) + len(re.findall(r"<a\b", html, flags=re.I)) < 4:
        issues.append("Add useful navigation and clear interactive calls to action.")

    routes = list(dict.fromkeys(required_routes or []))
    if len(routes) > 1:
        missing_views = [
            route for route in routes
            if not re.search(
                rf"(?:data-page|data-route-view|data-view)\s*=\s*['\"]{re.escape(route)}['\"]|id\s*=\s*['\"]page-{re.escape(route)}['\"]",
                html, flags=re.I,
            )
        ]
        missing_links = [
            route for route in routes
            if not re.search(
                rf"href\s*=\s*['\"]#/{re.escape(route)}(?:['\"?])|data-route\s*=\s*['\"]{re.escape(route)}['\"]",
                html, flags=re.I,
            )
        ]
        scripts = "\n".join(re.findall(r"<script\b[^>]*>(.*?)</script\s*>", html, flags=re.I | re.S))
        route_anchor_tags = re.findall(
            r"<a\b[^>]*href\s*=\s*['\"]#/[a-z0-9_-]+['\"][^>]*>",
            html,
            flags=re.I,
        )
        route_marker_names = {
            marker.lower()
            for tag in route_anchor_tags
            for marker in re.findall(r"\bdata-(route|nav|link)\s*=", tag, flags=re.I)
        }
        inconsistent_markers = len(route_marker_names) > 1
        unhandled_markers = [
            marker for marker in route_marker_names
            if not re.search(
                rf"data-{re.escape(marker)}|dataset\.{re.escape(marker.replace('-', '_'))}",
                scripts,
                flags=re.I,
            )
        ]
        has_hashchange = bool(re.search(r"addEventListener\s*\(\s*['\"]hashchange['\"]", scripts, flags=re.I))
        has_popstate = bool(re.search(r"addEventListener\s*\(\s*['\"]popstate['\"]", scripts, flags=re.I))
        has_route_click_handler = bool(
            re.search(r"addEventListener\s*\(\s*['\"]click['\"]", scripts, flags=re.I)
            and ("data-route" in scripts or any(f"data-{marker}" in scripts for marker in route_marker_names))
        )
        if missing_views or missing_links:
            issues.append(
                "Implement true separate client-side page views for every requested route, not a single long scrolling page. "
                f"Missing page views: {missing_views}; missing navigation links: {missing_links}. "
                "Use href='#/route', one data-page='route' view per route, and working hashchange/back/forward routing."
            )
        has_explicit_route_visibility = bool(
            re.search(
                r"style\.setProperty\(\s*['\\\"]display['\\\"]\s*,\s*['\\\"]block['\\\"]\s*,\s*['\\\"]important['\\\"]",
                scripts,
                flags=re.I,
            )
            and re.search(r"tribal-route-active", scripts, flags=re.I)
        )
        if inconsistent_markers or unhandled_markers or not has_hashchange or not has_popstate or not has_route_click_handler or not has_explicit_route_visibility:
            issues.append(
                "Multi-page navigation wiring is inconsistent or incomplete. Use ONE route attribute consistently on every route link, preferably data-route; "
                f"route-link attributes found: {sorted(route_marker_names)}, unhandled attributes: {unhandled_markers}. "
                "Attach one delegated click handler, render the page selected by location.hash, set the active view display to block !important, "
                "and support both hashchange and popstate. Do not mix data-link, data-nav and data-route."
            )
        if re.search(r"router\.navigate", html, flags=re.I) and not re.search(r"(?:window\.)?router\s*=|const\s+router\s*=|let\s+router\s*=", scripts, flags=re.I):
            issues.append(
                "A control calls router.navigate but no router object is defined. Define window.router.navigate or use the shared data-route click handler."
            )
        if "archireturn" in scripts.casefold():
            issues.append(
                "The JavaScript contains a malformed localStorage/getUser expression ('archireturn'). Fix the JavaScript syntax and never store passwords in localStorage."
            )
        if re.search(r'<form\b[^>]*\bid\s*=\s*""', html, flags=re.I):
            issues.append("Fix malformed form id attributes so the related JavaScript can find the form element.")
        if "fadeElsfadeEls" in scripts:
            issues.append("Fix the duplicated fadeElsfadeEls identifier so animation setup does not throw a JavaScript runtime error.")

    if "login" in routes:
        if not re.search(r"(?:data-page|data-route-view|data-view)\s*=\s*['\"]login['\"]", html, flags=re.I) or not re.search(r"type\s*=\s*['\"]password['\"]", html, flags=re.I):
            issues.append("Create a distinct Login page view with an accessible email/password form.")
    if "register" in routes:
        if not re.search(r"(?:data-page|data-route-view|data-view)\s*=\s*['\"]register['\"]", html, flags=re.I) or len(re.findall(r"type\s*=\s*['\"]password['\"]", html, flags=re.I)) < (3 if "login" in routes else 2):
            issues.append("Create a distinct Registration page view with an accessible password form and confirmation field; include a separate login password field when login is also requested.")

    if image_assets:
        decoded_html = html_unescape(html)
        embedded = [
            asset for asset in image_assets
            if asset.get("image_url") and asset["image_url"] in decoded_html
        ]
        if not embedded:
            issues.append(
                "Use the exact supplied Unsplash image_url values in the generated HTML; do not invent or rewrite image URLs."
            )
        else:
            missing_credit = [
                asset for asset in embedded
                if asset.get("photo_page")
                and asset["photo_page"].split("?")[0] not in decoded_html
            ]
            missing_name = [
                asset for asset in embedded
                if asset.get("photographer")
                and asset["photographer"] not in decoded_html
            ]
            missing_photographer_link = [
                asset for asset in embedded
                if asset.get("photographer_url")
                and asset["photographer_url"].split("?")[0] not in decoded_html
            ]
            if missing_credit or missing_name or missing_photographer_link:
                issues.append(
                    "Add visible Unsplash attribution for every used photo: show the photographer name and link to the supplied photo_page URL."
                )
    # Catch common broken/local paths that violate the standalone-file contract.
    if re.search(r"(?:src|href)\s*=\s*[\"'](?:\.\.?/|/)(?!/)", html, flags=re.I):
        issues.append("Remove local relative asset references; the page must run as one standalone HTML file.")
    return issues


async def _repair_html_quality(
    html: str,
    issues: list[str],
    blueprint: dict[str, Any],
    client: httpx.AsyncClient,
    headers: dict[str, str],
    image_assets: list[dict[str, str]] | None = None,
    required_routes: list[str] | None = None,
    user_instructions: str = "",
) -> str:
    """Use one bounded model pass to repair observable quality problems."""
    if not issues:
        return html
    if len(html) > MAX_REPAIR_SOURCE_CHARS:
        logger.warning(
            "Skipping HTML repair because source is %d characters (limit %d)",
            len(html), MAX_REPAIR_SOURCE_CHARS,
        )
        return html

    repair_prompt = (
        "You are a senior frontend QA engineer and creative director. Improve this "
        "website while preserving its brand, content, working interactions and "
        "single-file requirement. Fix every listed issue. Do not remove working "
        "features to make the page shorter. Return only one complete HTML document "
        "from <!DOCTYPE html> through </html>, with inline CSS and JavaScript.\n\n"
        "Required fixes:\n- " + "\n- ".join(issues) +
        "\n\nBusiness brief:\n" +
        json.dumps(blueprint, ensure_ascii=False, default=str)[:5000] +
        "\n\nRequired independent page routes (each must be a distinct view, not a scroll section):\n" +
        json.dumps(required_routes or [], ensure_ascii=False) +
        "\n\nAvailable Unsplash assets (use exact URLs and include attribution):\n" +
        json.dumps([
            {key: asset.get(key, "") for key in ("image_url", "alt", "photographer", "photographer_url", "photo_page")}
            for asset in (image_assets or [])[:PROMPT_IMAGE_ASSET_LIMIT]
        ], ensure_ascii=False)[:10000] +
        "\n\nCurrent HTML:\n" + html
    )
    payload = {
        "model": GROQ_WEBSITE_MODEL,
        "messages": [
            {"role": "system", "content": "Repair and polish standalone HTML. Output HTML only."},
            {"role": "user", "content": repair_prompt},
        ],
        "temperature": 0.25,
        "max_completion_tokens": GROQ_WEBSITE_REPAIR_MAX_COMPLETION_TOKENS,
        "reasoning_effort": GROQ_WEBSITE_REASONING_EFFORT,
        "stream": False,
    }
    try:
        response = await _post_groq_chat_completion(
            client, headers, payload, stage="HTML quality repair"
        )
        content = response.json()["choices"][0]["message"]["content"]
        repaired = _extract_html(content)
        repaired = _normalize_mult_page_navigation(repaired, required_routes)
        repaired_issues = _static_quality_audit(repaired, image_assets, required_routes, user_instructions)
        # Never accept a repair that is substantially shorter or adds more QA issues.
        if len(repaired) < min(len(html) * 0.65, 6500):
            logger.warning("Keeping original HTML: repair output was substantially shorter")
            return html
        if len(repaired_issues) > len(issues):
            logger.warning("Keeping original HTML: repair increased QA issues from %d to %d", len(issues), len(repaired_issues))
            return html
        return repaired
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError,
            StandaloneHTMLGenerationError) as exc:
        logger.warning("Website HTML quality repair failed; keeping original: %s", type(exc).__name__)
        return html


def _prompts(
    blueprint: dict[str, Any],
    additional_instructions: str,
    image_assets: list[dict[str, str]] | None = None,
) -> tuple[str, str]:
    system = r"""
You are the lead creative director, award-winning product designer, and senior
front-end engineer at a premium digital studio. Your job is to create a
visually distinctive, polished, production-quality FRONTEND website.

OUTPUT CONTRACT — NON-NEGOTIABLE
- Return exactly one complete HTML document, beginning with <!DOCTYPE html>
  and ending with </html>.
- The only deliverable is index.html.
- Put every CSS rule inside <style> and every JavaScript behavior inside
  <script>. No external CSS/JS files, imports, React, JSX, TSX, Vue, Angular,
  npm, package.json, build tools, or local assets.
- It must open by double-clicking index.html in Chrome or Edge.
- CDN libraries are optional; prefer native HTML/CSS/JS.
- Only use remote image URLs supplied in the image_assets array. Do not guess or fabricate stock-image URLs. Never use broken-image placeholders,
  grey "No Image" boxes, empty image panels, or blank decorative sections.
- Do not output Markdown fences, explanations, or a file list.

CREATIVE DIRECTION — MAKE IT LOOK LIKE AN ADVANCED AGENCY-BUILT WEBSITE
Do NOT produce a generic template, plain document, default browser controls,
or a minimal wireframe. Make deliberate visual decisions based on the business,
audience, and content:

DESIGN INTELLIGENCE — CREATE A DISTINCT DESIGN STRATEGY FOR EACH PROJECT
Before writing markup, silently infer a compact design strategy from the user's
brief. Do not print the strategy or expose internal reasoning. Make these choices
consistent across every route:
- Industry and audience fit: identify the actual industry, primary audience,
  audience needs, trust expectations and the main conversion/action goal.
- Brand personality: choose 3–5 fitting traits (for example: editorial, warm,
  technical, playful, premium, calm, energetic or utilitarian) and express them
  through layout, type, color, imagery and interaction—not just adjectives.
- Visual signature: define one memorable motif or composition (such as a split
  hero, oversized type, product stage, editorial image rail, geometric pattern,
  map-like diagram or data-led visual) and reuse it selectively as a brand cue.
- Palette: choose a restrained palette with accessible foreground/background
  pairings, one primary action color, supporting neutrals and a deliberate accent.
  Avoid defaulting to the same green/white or purple gradient for unrelated briefs.
- Typography: select a display/body hierarchy with clear scale, line length,
  weight and responsive sizing. Use a safe fallback stack for every remote font.
- Layout grammar: choose a small set of complementary section patterns and vary
  page composition. Do not repeat identical hero-and-three-card sections across
  every route or project.
- Imagery: match subject, crop, lighting and visual tone to the user's industry
  and audience. Prefer supplied image assets; when unavailable, create purposeful
  inline SVG/CSS illustrations or product compositions rather than empty panels.
- Conversion hierarchy: make the primary action obvious, keep secondary actions
  quieter, and place trust, proof and supporting information where users need it.
- Responsive behavior: define how the signature composition adapts at mobile,
  tablet and desktop widths; prevent horizontal overflow and cramped controls.
- Accessibility: maintain readable contrast, visible focus, semantic landmarks,
  keyboard-operable controls, descriptive labels and reduced-motion support.

The final result must look deliberately designed for the specific brief. Two
unrelated project briefs must not receive the same palette, hero composition,
section order and card treatment by default. Preserve one coherent brand system
within a project while giving its individual pages distinct, purposeful layouts.
- Establish a memorable art direction: strong hero composition, confident
  typography, rich but controlled palette, intentional whitespace, layered
  surfaces, depth, and clear visual hierarchy.
- Use a distinctive layout, not the same centered title + cards pattern for
  every project. Mix asymmetric grids, editorial split layouts, overlapping
  elements, full-bleed visual moments, bento layouts, product showcases,
  visual storytelling, and carefully composed sections where appropriate.
- Make the first screen immediately impressive. The hero must have a strong
  headline, concise supporting copy, a clear primary CTA, and a real visual
  focal point such as a relevant photograph, collage, illustration made with
  CSS/SVG, product composition, or layered visual card.
- Support any website category, industry, audience, or business model described by the user; never assume the project is a grocery, retail, or food website. Derive visual choices and image subjects from the user's actual project brief. Use the supplied image asset library when present. Copy each selected image_url exactly as supplied; do not alter, shorten, encode, or invent image URLs. Keep photographer attribution links near the image or in a credits area/footer using the supplied photographer_url and photo_page.
  Use different supplied images for different products/sections where appropriate. If fewer than 3 assets are supplied, do NOT fabricate external image URLs. Create original inline SVG, CSS compositions, product mockups, diagrams, or typographic layouts for remaining visual moments.
  Never use grey "No Image" boxes or broken-image placeholders.
- For product cards, use an image area with object-fit: cover, attractive
  cropping, consistent aspect ratios, and graceful onerror fallback.
- Avoid low-contrast text. Never put white text on a pale background or dark
  text on a dark background. Check every hero overlay and section pairing.
- Use a coherent type system with expressive display headings and highly
  readable body text. System font stacks are acceptable; Google Fonts may be
  loaded remotely with a sensible fallback.
- Add fine details: subtle borders, shadows, gradients, badges, iconography,
  hover states, micro-interactions, and responsive spacing. Avoid excessive
  glassmorphism, random gradients, emoji-only icons, and visual clutter.
- The design must feel intentionally art-directed for THIS brief, not copied
  from a generic starter theme.

FUNCTIONAL INTEGRITY — REQUIRED
- Compare every literal getElementById() reference against a real HTML element ID.
- Do not create duplicate IDs or multiple competing submit handlers for one form.
- Keep cart list, count, empty state, quantities, remove controls and totals in sync.
- Keep checkout/login/register feedback elements aligned with their form markup.
- Never create malformed nested buttons or broken template literals.
- Never paste the full user prompt into a fallback route.
- Do not invent business history, delivery promises, certifications, testimonials,
  addresses, real stock or unprovided prices. Label sample prices as illustrative.
- Frontend-only order, payment, login and contact actions must be clearly labelled demo.

RETAIL DESIGN SYSTEM
- For grocery/retail, design a complete branded storefront: announcement bar,
  refined header, category discovery, editorial hero, best-seller merchandising,
  promotional feature band, delivery/trust information and footer.
- Use varied layouts instead of repeating the same card grid. Establish consistent
  design tokens for typography, spacing, color, radius, shadow and image crop.
- Keep admin/dashboard tools out of public customer navigation unless requested.

RICH PAGE CONTENT AND POLISHED USER EXPERIENCE
- Every requested route must feel like a complete page, not a title with one short paragraph.
  Give each route its own page heading, useful introduction, 2–4 relevant content blocks,
  meaningful imagery or visual composition, and a clear next action where appropriate.
- Do not copy the same hero, paragraphs or cards across every route. About should explain
  the organisation and its approach; Services should explain deliverables and process;
  Portfolio should have browsable work items; Contact should have a useful enquiry form;
  Login and Registration should be focused, accessible forms; Dashboard should have useful
  empty/demo states when no backend data exists.
- Write specific, helpful copy from the user's brief. Avoid generic filler and lorem ipsum.
  Add FAQs, process steps, comparison tables, feature details or helpful guidance only when
  they genuinely suit the project. Do not invent real awards, client names, testimonials,
  addresses, metrics or certifications.
- Add a coherent motion system: page entrance, reveal-on-scroll, restrained image zoom,
  button feedback and menu transitions. Keep motion purposeful, lightweight and accessible.
  Respect prefers-reduced-motion by disabling non-essential transitions and scroll reveals.
  Re-trigger reveal setup after each route change so newly opened pages animate correctly.
- Make mobile navigation, validation messages, filter states, empty states and success states
  visually polished. Every interaction should give the user clear feedback.
- Every requested page must contain useful, project-specific context: a proper page heading,
  an introductory paragraph, at least two meaningful content blocks, and a next-step action.
  Prefer specific copy, process explanations, FAQs, project details and decision-helpful content
  over vague slogans. Keep the same brand system while giving each page a distinct layout.
- Use a coherent animation system: page entrance, staggered reveal, image hover/zoom, card lift,
  button feedback and menu transition. Do not animate every element constantly.

MULTI-PAGE NAVIGATION AND ACCOUNT SCREENS
- A single index.html file does NOT mean the website must be one long scrolling page.
- Treat each item in required_route_views as a distinct, independently navigable page view.
  Do not implement About, Services, Portfolio, Contact, Login, or Registration as
  merely anchors that scroll down the Home page when they are listed as routes.
- Implement a lightweight client-side hash router using routes such as #/home,
  #/about, #/portfolio, #/services, #/contact, #/login and #/register.
- Provide one dedicated content view per route using the exact markup contract
  <main> with child elements such as <section data-page="home"> and
  <section data-page="about">. Only the active page view should be visible.
- Navigation links must use href="#/route" AND data-route="route" consistently
  on every route link in both header and footer. Do not mix data-link, data-nav,
  data-navigate and data-route.
- IMPORTANT: Do NOT write navigation/router JavaScript yourself. Tribal AI injects
  one tested, shared router after generation. Your job is to create page views marked
  with data-page="route" and route links marked with data-route="route" only.
  Do not define showPage(), router.navigate(), hashchange/popstate handlers, or
  competing click handlers for page navigation.
- For route buttons, use data-route="route" and type="button". Do not use inline
  onclick handlers for page navigation.
- Make only the selected page view visible. Use the same route ID for the
  href hash, data-route value, and matching data-page view.
- Do not replace route links with href="#about" section scrolling when a separate
  About route is requested. Sections within each route may still use section anchors.
- Create Login and Registration views only when they are requested in the brief,
  required_route_views, or additional instructions. Make them polished, accessible,
  distinct screens with email/password fields, password confirmation on registration,
  client-side validation, and links between the two screens.
- For standalone frontends without a backend, label authentication as a DEMO. Never
  claim an account was created or a user was authenticated; do not persist passwords
  or store credentials in localStorage. Explain that real authentication needs a
  secure backend. Preserve a clean integration point for a future auth API.
- If the user explicitly requests separate physical HTML files or a multi-file
  framework project, do not pretend hash views are separate files; follow the
  selected project mode and its output contract instead.

MOTION AND INTERACTION
- Add purposeful, smooth motion: initial hero entrance, staggered section/card
  reveals using IntersectionObserver, refined hover lift/image zoom, animated
  navigation indicator, button feedback, and tasteful background movement
  where it supports the design.
- Use CSS keyframes and IntersectionObserver; respect prefers-reduced-motion.
- Animations must be smooth and restrained, not distracting or constantly
  moving. Avoid flashing, aggressive parallax, and excessive bouncing.
- Every visible control must work: navigation anchors or page switching,
  mobile menu, search/filter/sort where relevant, tabs/accordions, cart
  add/remove/quantity and total where relevant, and form validation/feedback.
- Do not use href="#" for dead links. Use real section anchors or buttons.
- Make the layout responsive at mobile, tablet, and desktop sizes.
- Use accessible semantic HTML, labels, focus states, keyboard behavior,
  descriptive image alt text, and adequate color contrast.

CONTENT AND COMPLETENESS
- Use the user's business name, product names, audience, features, and
  requirements from the brief. Do not replace them with unrelated filler.
- Create a complete page flow: navigation, hero, meaningful content sections,
  proof/trust, useful calls to action, and a polished footer. Include only
  sections that make sense; do not create empty sections just to fill space.
- Do not repeat the same footer, hero, blank panel, or section multiple times.
- Do not leave huge empty whitespace blocks, unexplained blank rectangles,
  placeholder copy, TODOs, or unfinished components.
- Forms should validate locally and show a clear demo confirmation.
- Browser localStorage may support a local demo cart or preferences.
- Product names and prices from the brief must be preserved. If no prices are
  supplied, use clearly illustrative sample prices and label them as examples.
- Never invent claims, certifications, testimonials, addresses, or guarantees.

TRUTHFUL FUNCTIONALITY AND SAFETY
- A standalone frontend can demonstrate interactions locally, but it cannot
  provide real secure authentication, payment processing, email delivery,
  shared database persistence, or multi-user server-side workflows.
- Do not claim that those backend capabilities are live. Clearly label
  account/checkout/contact flows as demos when they are frontend-only.
- Never include API keys, passwords, secrets, or private credentials.
- Avoid unsafe eval, remote code injection, or dynamically executing user input.

FINAL QUALITY CHECK BEFORE RESPONDING
Silently verify:
1. Exactly one complete HTML document is present.
2. All styling and application JavaScript are inline.
3. There are no local asset references or extra files required.
4. Every image has useful alt text and a graceful fallback.
5. Hero text has strong contrast and is readable.
6. No empty/duplicate sections or grey "No Image" placeholders remain.
7. Every visible button/link has a meaningful action.
8. The page is responsive and reduced-motion friendly.
9. The result looks custom-designed, image-rich, and premium.
10. Every navigation link uses the same data-route convention as the click handler.
11. Direct hash routes, hashchange, browser Back and Forward all show the right page.
12. No JavaScript syntax errors, malformed localStorage calls, or undefined router references.
Return only the HTML.
""".strip()

    required_routes = _required_route_slugs(blueprint, additional_instructions)
    builder_mode = str(blueprint.get("builder_mode", "quick")).strip().lower()
    delivery_scope = (
        "This is the single-file frontend edition of a Business Website. Build the full customer-facing experience "
        "and polished client-side views for requested business operations, but do not claim that authentication, "
        "inventory persistence, GST filing, payment capture, WhatsApp delivery, shipping labels, or admin changes "
        "are live server features. Such actions must be labelled as demonstrations or clearly documented API "
        "integration points. The generated deliverable must remain exactly one index.html."
        if builder_mode == "business"
        else "This is a standalone single-file frontend. Backend-dependent actions must be labelled as demonstrations."
    )
    brief = {
        "website_blueprint": blueprint,
        "delivery_scope": delivery_scope,
        "required_route_views": required_routes,
        "routing_requirement": (
            "Create distinct client-side page views for each required route; do not collapse them into scroll sections. "
            "Use #/route navigation and support browser history."
            if len(required_routes) > 1 else
            "Use a single-page layout only if the brief genuinely requests a one-page landing site."
        ),
        "image_assets": [
            {
                key: asset.get(key, "")
                for key in ("image_url", "alt", "photographer", "photographer_url", "photo_page")
            }
            for asset in (image_assets or [])[:PROMPT_IMAGE_ASSET_LIMIT]
        ],
        "additional_instructions": (additional_instructions or "")[:5000],
        "visual_quality_priority": (
            "Prioritize visual quality, imagery, creative layout, animation, "
            "readability and complete working interactions. Do not simplify "
            "the design merely to save tokens."
        ),
    }
    user = (
        "Design and implement this website as a premium creative studio would. "
        "Use required_route_views exactly: each requested page must be its own navigable view, "
        "not just an anchor section on the home page. Preserve the business purpose, "
        "brand details, requested features and product data. Make it visually "
        "rich, original, image-led and animated, while obeying the single-file "
        "HTML contract. For Business Website single-file output, create the complete "
        "frontend experience in index.html and truthfully label backend-dependent actions "
        "as demos or integration points.\n\n"
        + json.dumps(brief, ensure_ascii=False, default=str)[:18000]
    )
    return system, user


def _strip_html_fence(content: str) -> str:
    """Remove optional Markdown fences without damaging partial HTML output."""
    text = (content or "").strip()
    text = re.sub(r"^```(?:html)?\s*", "", text, flags=re.I)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _extract_html_prefix(content: str) -> str:
    """Return the HTML document prefix even when Groq stopped mid-document."""
    if not isinstance(content, str) or not content.strip():
        raise StandaloneHTMLGenerationError("Groq returned an empty response.")
    text = _strip_html_fence(content)
    start = re.search(r"<!doctype\s+html|<html\b", text, flags=re.I)
    if not start:
        raise StandaloneHTMLGenerationError(
            "Groq did not start its response with an HTML document."
        )
    html = text[start.start():].strip()
    if len(html) > MAX_HTML_CHARS:
        raise StandaloneHTMLGenerationError(
            f"Generated HTML exceeds the {MAX_HTML_CHARS:,}-character safety limit."
        )
    return html


def _append_html_continuation(existing: str, continuation: str) -> str:
    """Append a continuation while removing an exact repeated boundary."""
    piece = _strip_html_fence(continuation)
    if not piece:
        return existing

    # Some models repeat a short portion of the supplied tail before continuing.
    max_overlap = min(len(existing), len(piece), 3000)
    for overlap in range(max_overlap, 48, -1):
        if existing[-overlap:] == piece[:overlap]:
            return existing + piece[overlap:]
    # Preserve the exact byte boundary; the model is instructed to continue at
    # the next character, and inserting whitespace can break a JS token/string.
    return existing + piece


def _extract_html(content: str) -> str:
    """Validate and return a complete standalone HTML document."""
    html = _extract_html_prefix(content)
    end = re.search(r"</html\s*>", html, flags=re.I)
    if not end:
        raise StandaloneHTMLGenerationError(
            "Groq returned incomplete HTML without a closing </html> tag."
        )

    html = html[:end.end()].strip()
    if re.search(
        r"""(?:src|href)\s*=\s*["'](?:\.{1,2}/|/)["']""",
        html,
        flags=re.I,
    ):
        raise StandaloneHTMLGenerationError(
            "Generated HTML references a local asset. Inline all CSS and JavaScript."
        )

    if not re.search(r"<style\b", html, flags=re.I):
        raise StandaloneHTMLGenerationError(
            "Generated page has no embedded CSS. Please regenerate."
        )
    return html


def _visible_message_content(message: dict[str, Any]) -> str:
    """Extract visible assistant text without treating reasoning as website code."""
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        chunks: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") in {"text", "output_text"}:
                text = item.get("text")
                if isinstance(text, str) and text.strip():
                    chunks.append(text)
        return "\n".join(chunks).strip()
    return ""


async def _generate_html_with_continuations(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    initial_payload: dict[str, Any],
    blueprint: dict[str, Any],
    required_routes: list[str],
) -> tuple[str, int, str]:
    """Generate HTML in bounded chunks if Groq truncates the first response.

    Continuation prompts contain only the final HTML tail rather than the entire
    original design prompt/document, keeping subsequent TPM reservations lower.
    """
    response = await _post_groq_chat_completion(
        client, headers, initial_payload, stage="website HTML generation"
    )
    data = response.json()
    choices = data.get("choices") or []
    if not choices:
        raise StandaloneHTMLGenerationError("Groq returned no completion choices.")

    choice = choices[0]
    message = choice.get("message") or {}
    content = _visible_message_content(message)
    finish_reason = str(choice.get("finish_reason") or "unknown")
    usage = data.get("usage") or {}
    prompt_tokens = usage.get("prompt_tokens")
    completion_tokens = usage.get("completion_tokens")
    total_tokens = usage.get("total_tokens")

    # Log provider-side diagnostics for both successful and incomplete responses.
    # This is observability only: it does not trigger another Groq request.
    logger.info(
        "Groq initial website generation diagnostics | "
        "model=%s | finish_reason=%s | prompt_tokens=%s | "
        "completion_tokens=%s | total_tokens=%s | html_chars=%d",
        GROQ_WEBSITE_MODEL,
        finish_reason,
        prompt_tokens,
        completion_tokens,
        total_tokens,
        len(content),
    )
    if not content:
        reasoning_chars = len(str(message.get("reasoning") or ""))
        refusal = str(message.get("refusal") or "").strip()
        logger.warning(
            "Groq returned no visible HTML in initial generation (finish_reason=%s, reasoning_chars=%d, refusal=%s)",
            finish_reason, reasoning_chars, bool(refusal),
        )
        detail = f"Groq returned no visible HTML (finish_reason={finish_reason})."
        if refusal:
            detail += f" Provider refusal: {refusal[:300]}"
        elif reasoning_chars:
            detail += " The model produced reasoning but no visible HTML; reduce reasoning effort or retry."
        raise StandaloneHTMLGenerationError(detail)

    html = _extract_html_prefix(content)
    if re.search(r"</html\s*>", html, flags=re.I):
        return _extract_html(html), 0, finish_reason

    continuations = 0
    empty_retries = 0
    use_compact_retry = False
    if GROQ_WEBSITE_MAX_CONTINUATIONS == 0:
        diagnostic_detail = (
            f"finish_reason={finish_reason}, "
            f"prompt_tokens={prompt_tokens if prompt_tokens is not None else 'unreported'}, "
            f"completion_tokens={completion_tokens if completion_tokens is not None else 'unreported'}, "
            f"total_tokens={total_tokens if total_tokens is not None else 'unreported'}, "
            f"html_chars={len(content)}"
        )
        logger.warning(
            "Groq initial website response was incomplete; no continuation configured | %s",
            diagnostic_detail,
        )
        raise StandaloneHTMLGenerationError(
            "Groq's first response did not contain a complete HTML document. "
            "No continuation request was made, to preserve the one-request token budget. "
            f"Provider diagnostics: {diagnostic_detail}. "
            "If finish_reason is 'length', the response likely hit its completion-token limit; "
            "if it is 'stop', the model ended without completing the document. "
            "Reduce the requested page/features scope before increasing token limits."
        )
    while continuations < GROQ_WEBSITE_MAX_CONTINUATIONS:
        if len(html) >= MAX_HTML_CHARS:
            raise StandaloneHTMLGenerationError(
                f"Generated HTML exceeded the {MAX_HTML_CHARS:,}-character safety limit while continuing."
            )

        if use_compact_retry:
            # Retry with a shorter tail and a direct instruction. This is useful
            # when GPT-OSS returns only reasoning and no visible continuation.
            tail = html[-2200:]
            continuation_prompt = (
                "OUTPUT CODE NOW. Continue this incomplete HTML file. The next "
                "character must follow the supplied tail. Do not explain, analyse, "
                "or repeat the tail. Finish any open HTML/CSS/JavaScript and include "
                "the closing </html> tag. Return only the missing code.\n\n"
                f"Project: {str(blueprint.get('project_name', 'Website'))[:80]}\n"
                f"Required routes: {json.dumps(required_routes, ensure_ascii=False)}\n"
                f"Last existing HTML characters (context only):\n{tail}"
            )
            stage = f"HTML continuation recovery {empty_retries}"
        else:
            tail = html[-5000:]
            continuation_prompt = (
                "Continue this incomplete HTML document from the exact next character. "
                "Do not restart, repeat the supplied tail, analyse, or add explanations. "
                "Return only the remaining HTML/CSS/JavaScript needed to complete the "
                "same index.html file, including </html>.\n\n"
                f"Project: {str(blueprint.get('project_name', 'Website'))[:120]}\n"
                f"Required page routes: {json.dumps(required_routes, ensure_ascii=False)}\n"
                f"Current document ending (context only):\n{tail}"
            )
            stage = f"HTML continuation {continuations + 1}"

        continuation_payload = {
            "model": GROQ_WEBSITE_MODEL,
            "messages": [
                {
                    "role": "system",
                    "content": "You are a code completion engine. Output the missing HTML code immediately. No analysis or explanations.",
                },
                {"role": "user", "content": continuation_prompt},
            ],
            "temperature": 0.1,
            "max_completion_tokens": GROQ_WEBSITE_CONTINUATION_MAX_COMPLETION_TOKENS,
            "reasoning_effort": GROQ_WEBSITE_REASONING_EFFORT,
            "stream": False,
        }
        try:
            response = await _post_groq_chat_completion(
                client, headers, continuation_payload, stage=stage
            )
        except StandaloneHTMLGenerationError as exc:
            exc.partial_html = html
            exc.stage = stage
            raise
        except httpx.HTTPError as exc:
            raise StandaloneHTMLGenerationError(
                f"Groq continuation failed during {stage}: {type(exc).__name__}.",
                partial_html=html, stage=stage,
            ) from exc
        data = response.json()
        choices = data.get("choices") or []
        if not choices:
            raise StandaloneHTMLGenerationError(
                f"Groq returned no choices during {stage}.",
                partial_html=html, stage=stage,
            )
        choice = choices[0]
        message = choice.get("message") or {}
        piece = _visible_message_content(message)
        finish_reason = str(choice.get("finish_reason") or "unknown")

        if not piece:
            reasoning_chars = len(str(message.get("reasoning") or ""))
            refusal = str(message.get("refusal") or "").strip()
            usage = data.get("usage") or {}
            logger.warning(
                "Groq returned empty visible continuation (stage=%s, finish_reason=%s, reasoning_chars=%d, completion_tokens=%s, refusal=%s)",
                stage, finish_reason, reasoning_chars, usage.get("completion_tokens"), bool(refusal),
            )
            if refusal:
                raise StandaloneHTMLGenerationError(
                    f"Groq refused the HTML continuation: {refusal[:300]}"
                )
            if empty_retries < GROQ_WEBSITE_EMPTY_CONTINUATION_RETRIES:
                empty_retries += 1
                use_compact_retry = True
                continue
            detail = (
                "Groq returned an empty visible HTML continuation even after a compact retry "
                f"(finish_reason={finish_reason}, reasoning_chars={reasoning_chars}, "
                f"completion_tokens={usage.get('completion_tokens', 'unknown')}). "
                "This is not proof of a TPM rate limit. Try again, or temporarily use a non-reasoning website model."
            )
            raise StandaloneHTMLGenerationError(detail)

        use_compact_retry = False
        # If the model unexpectedly restarts with a complete document, use it
        # rather than appending a second document to the partial one.
        if re.search(r"<!doctype\s+html|<html\b", piece, flags=re.I) and re.search(
            r"</html\s*>", piece, flags=re.I
        ):
            html = _extract_html(piece)
            continuations += 1
            return html, continuations, finish_reason

        html = _append_html_continuation(html, piece)
        continuations += 1
        if re.search(r"</html\s*>", html, flags=re.I):
            return _extract_html(html), continuations, finish_reason

        logger.warning(
            "Groq HTML remains incomplete after continuation %d (finish_reason=%s, chars=%d)",
            continuations, finish_reason, len(html),
        )

    raise StandaloneHTMLGenerationError(
        "Groq stopped before completing the HTML document after "
        f"{GROQ_WEBSITE_MAX_CONTINUATIONS} continuation attempts "
        f"(last finish_reason={finish_reason}, accumulated_chars={len(html)}). "
        "The output may still be exceeding the available token budget; retry after the rate window resets."
    )


async def generate_standalone_html(
    blueprint: dict[str, Any],
    additional_instructions: str = "",
) -> dict[str, Any]:
    """Generate one premium standalone index.html with image retrieval and QA repair."""
    headers = {
        "Authorization": f"Bearer {_get_api_key()}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=GROQ_WEBSITE_TIMEOUT) as client:
            # Image search is optional. If no Unsplash key is configured, the
            # generator still works and uses model-selected imagery/compositions.
            image_assets = await _search_unsplash_assets(blueprint, client)
            system_prompt, user_prompt = _prompts(
                blueprint,
                additional_instructions,
                image_assets=image_assets,
            )
            payload = {
                "model": GROQ_WEBSITE_MODEL,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.45,
                "max_completion_tokens": GROQ_WEBSITE_MAX_COMPLETION_TOKENS,
                "reasoning_effort": GROQ_WEBSITE_REASONING_EFFORT,
                "stream": False,
            }
            required_routes = _required_route_slugs(blueprint, additional_instructions)
            html, continuation_count, final_finish_reason = await _generate_html_with_continuations(
                client, headers, payload, blueprint, required_routes
            )
            html = _normalize_mult_page_navigation(html, required_routes, blueprint, image_assets)
            issues_before = _static_quality_audit(html, image_assets, required_routes, additional_instructions)
            repair_used = False
            if AUTO_REPAIR_HTML_WITH_LLM and issues_before:
                html = await _repair_html_quality(
                    html, issues_before, blueprint, client, headers, image_assets, required_routes, additional_instructions
                )
                html = _normalize_mult_page_navigation(html, required_routes, blueprint, image_assets)
                repair_used = True
            else:
                logger.info(
                    "Skipped secondary Groq HTML repair to conserve tokens; deterministic repairs and route wiring are applied locally. Issues: %d",
                    len(issues_before),
                )
            issues_after = _static_quality_audit(html, image_assets, required_routes, additional_instructions)
            critical_navigation_failures = [
                issue for issue in issues_after
                if issue.startswith("Multi-page navigation wiring is inconsistent or incomplete.")
                or issue.startswith("Implement true separate client-side page views for every requested route")
                or issue.startswith("A control calls router.navigate but no router object is defined.")
                or issue.startswith("The JavaScript contains a malformed localStorage/getUser expression")
                or issue.startswith("Fix JavaScript-to-DOM ID mismatches.")
                or issue.startswith("Repair malformed nested button markup.")
                or issue.startswith("Remove raw user-prompt text from generated page content.")
            ]
            if critical_navigation_failures:
                raise StandaloneHTMLGenerationError(
                    "Generated website failed its navigation integrity checks after automatic repair: "
                    + " | ".join(critical_navigation_failures)
                )
            unsplash_downloads_tracked = await _trigger_unsplash_downloads(
                image_assets, html, client
            )

    except httpx.TimeoutException as exc:
        raise StandaloneHTMLGenerationError(
            "Groq website generation timed out. Please try again."
        ) from exc
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        try:
            detail = exc.response.json()
        except ValueError:
            detail = exc.response.text[:1000]
        raise StandaloneHTMLGenerationError(
            f"AI provider returned HTTP {status}: {str(detail)[:1200]}"
        ) from exc
    except httpx.HTTPError as exc:
        raise StandaloneHTMLGenerationError(
            f"Could not connect to an external service: {type(exc).__name__}."
        ) from exc
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise StandaloneHTMLGenerationError(
            "AI provider returned an unexpected response format."
        ) from exc

    return {
        "files": {"index.html": html},
        "provider": "groq_standalone",
        "model": GROQ_WEBSITE_MODEL,
        "total_characters": len(html),
        "quality_review": {
            "reviewed": True,
            "required_route_views": _required_route_slugs(blueprint, additional_instructions),
            "initial_issues": len(issues_before),
            "remaining_issues": issues_after,
            "llm_repair_used": repair_used,
            "navigation_router": "deterministic_single_router_v3",
            "image_assets_found": len(image_assets),
            "image_assets_used": sum(
                1 for asset in image_assets
                if asset.get("image_url") and asset["image_url"] in html_unescape(html)
            ),
            "unsplash_downloads_tracked": unsplash_downloads_tracked,
            "image_provider": "unsplash" if image_assets else "inline_css_or_svg",
            "image_search_queries": _image_search_queries(blueprint),
            "max_completion_tokens": GROQ_WEBSITE_MAX_COMPLETION_TOKENS,
            "continuation_max_completion_tokens": GROQ_WEBSITE_CONTINUATION_MAX_COMPLETION_TOKENS,
            "continuations_used": continuation_count,
            "continuations_enabled": GROQ_WEBSITE_MAX_CONTINUATIONS > 0,
            "single_request_default": GROQ_WEBSITE_MAX_CONTINUATIONS == 0,
            "final_finish_reason": final_finish_reason,
            "rate_limit_retries": GROQ_RATE_LIMIT_MAX_RETRIES,
            "reasoning_effort": GROQ_WEBSITE_REASONING_EFFORT,
            "empty_continuation_retries": GROQ_WEBSITE_EMPTY_CONTINUATION_RETRIES,
        },
    }
