"""Reliable single-file HTML generator for Tribal AI Website Builder.

Qwen3 generates CSS, body markup and JavaScript as bounded fragments. Python owns
the document shell and closing tags, so model output cannot leave index.html
missing </html>. Public API signature and return contract are preserved.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx

DEFAULT_BASE_URL = "http://127.0.0.1:8081/v1"
DEFAULT_MODEL = "Qwen3-4B"
MAX_FILE_CHARS = 200_000


class CodeGenerationError(RuntimeError):
    pass


def _brief(value: Any, limit: int = 7000) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)[:limit]


def _clean(text: str) -> str:
    text = (text or "").strip()
    text = re.sub(r"^\s*```(?:html|css|javascript|js)?\s*", "", text, flags=re.I)
    text = re.sub(r"\s*```\s*$", "", text)
    return text.strip()


def _strip_document_wrappers(fragment: str) -> str:
    """Keep only fragment content if the model accidentally emits document tags."""
    fragment = re.sub(r"<!doctype\s+html\s*>", "", fragment, flags=re.I)
    fragment = re.sub(r"</?(?:html|head|body)\b[^>]*>", "", fragment, flags=re.I)
    fragment = re.sub(r"<title\b[^>]*>.*?</title>", "", fragment, flags=re.I | re.S)
    return fragment.strip()


def _pages(blueprint: dict[str, Any]) -> list[str]:
    raw = blueprint.get("pages") or blueprint.get("application_pages") or []
    if isinstance(raw, str):
        raw = [raw]
    return [str(x) for x in raw if str(x).strip()][:10]


def _prompt(blueprint: dict[str, Any], instructions: str, part: str) -> str:
    return f"""
You are a senior product designer and frontend engineer creating a premium,
responsive website as a SINGLE self-contained HTML file.

PROJECT BLUEPRINT:
{_brief(blueprint)}

USER INSTRUCTIONS:
{instructions[:4000] if instructions else "Follow the blueprint."}

TASK:
{part}

GLOBAL RULES:
- Output only the requested fragment, not a full HTML document.
- No JSON, markdown fences, explanations or file names.
- Do not include <!doctype>, <html>, <head>, <body>, <title> or their closing tags.
- Use semantic accessible HTML, responsive design, polished visual hierarchy.
- Vanilla HTML/CSS/JavaScript only. No React, Next, Streamlit, build tools or dependencies.
- Realistic content; working client-side controls and validation.
- No fake successful payments/authentication/backend operations.
- No eval, shell commands or remote script injection.
- Keep the output concise enough to fit this one section.
""".strip()


async def _ask(
    client: httpx.AsyncClient,
    endpoint: str,
    model: str,
    prompt: str,
    max_tokens: int,
    timeout: float,
) -> str:
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "Return only the requested raw code fragment. No JSON or markdown."},
            {"role": "user", "content": prompt + "\n/no_think"},
        ],
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "stream": False,
    }
    try:
        response = await client.post(f"{endpoint}/chat/completions", json=payload, timeout=timeout)
        response.raise_for_status()
        data = response.json()
    except httpx.TimeoutException as exc:
        raise CodeGenerationError(f"Qwen3 timed out after {timeout:g} seconds.") from exc
    except httpx.HTTPStatusError as exc:
        raise CodeGenerationError(f"Qwen3 HTTP {exc.response.status_code}: {exc.response.text[:700]}") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise CodeGenerationError(f"Could not contact Qwen3: {exc}") from exc

    try:
        choice = data["choices"][0]
        content = choice["message"].get("content", "")
        finish_reason = choice.get("finish_reason")
    except (KeyError, IndexError, TypeError) as exc:
        raise CodeGenerationError("Unexpected response from Qwen3.") from exc

    if not content or not content.strip():
        raise CodeGenerationError("Qwen3 returned an empty code fragment.")
    if finish_reason == "length":
        raise CodeGenerationError(
            "Qwen3 reached its token limit while generating one website section. "
            "Shorten the website description or lower the section complexity."
        )
    return _clean(content)


async def _generate_fragment(
    client: httpx.AsyncClient,
    endpoint: str,
    model: str,
    blueprint: dict[str, Any],
    instructions: str,
    task: str,
    tokens: int,
    timeout: float,
) -> str:
    prompt = _prompt(blueprint, instructions, task)
    try:
        return await _ask(client, endpoint, model, prompt, tokens, timeout)
    except CodeGenerationError as first:
        # One smaller retry for a section. Other successful sections remain unaffected.
        retry = prompt + "\n\nRETRY: produce a shorter, simpler fragment (about half the length), preserving essential requirements."
        try:
            return await _ask(client, endpoint, model, retry, max(900, tokens - 500), timeout)
        except CodeGenerationError as second:
            raise CodeGenerationError(f"Could not generate a website section. {second}") from first


async def generate_project_files(
    blueprint: dict[str, Any],
    user_instructions: str = "",
    *,
    base_url: str | None = None,
    model: str | None = None,
    timeout_seconds: float | None = None,
) -> dict[str, Any]:
    """Generate one index.html using fragments inside a Python-owned HTML shell."""
    endpoint = (base_url or os.getenv("WEBSITE_BUILDER_LLM_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    model_name = model or os.getenv("WEBSITE_BUILDER_LLM_MODEL") or DEFAULT_MODEL
    timeout = timeout_seconds or float(os.getenv("WEBSITE_BUILDER_LLM_TIMEOUT", "240"))
    pages = _pages(blueprint)
    split = (len(pages) + 1) // 2
    first_pages = pages[:split] if pages else []
    second_pages = pages[split:] if pages else []

    async with httpx.AsyncClient(timeout=timeout) as client:
        css = await _generate_fragment(
            client, endpoint, model_name, blueprint, user_instructions,
            "Generate ONLY the website's complete CSS stylesheet. Include responsive "
            "breakpoints, polished layout, typography, colours, hover/focus states and "
            "mobile navigation styles. Output CSS declarations/rules only, no <style> tags.",
            1700, timeout,
        )
        header_hero = await _generate_fragment(
            client, endpoint, model_name, blueprint, user_instructions,
            "Generate the website header/navigation and hero section as HTML body "
            "fragments. Use ids/classes that can be targeted by JavaScript. Do not "
            "generate outer document tags or style/script tags.",
            1700, timeout,
        )
        main_one = await _generate_fragment(
            client, endpoint, model_name, blueprint, user_instructions,
            f"Generate the first half of the website's main content as HTML body fragments. "
            f"Include key features and useful content. Relevant pages: {_brief(first_pages)}. "
            "Do not repeat header or hero. Do not add document/style/script tags.",
            1700, timeout,
        )
        main_two = await _generate_fragment(
            client, endpoint, model_name, blueprint, user_instructions,
            f"Generate the remaining main content and footer as HTML body fragments. "
            f"Relevant pages: {_brief(second_pages or pages)}. Do not repeat earlier "
            "sections. Do not add document/style/script tags.",
            1500, timeout,
        )
        js = await _generate_fragment(
            client, endpoint, model_name, blueprint, user_instructions,
            "Generate ONLY vanilla JavaScript for the visible controls in this website: "
            "mobile menu, navigation, forms with client-side validation, tabs/filters "
            "where present, and useful interactions. Use safe DOM APIs. Output JS only, "
            "no <script> tags. Keep it concise.",
            1200, timeout,
        )

    css = _strip_document_wrappers(css)
    body = "\n\n".join(
        _strip_document_wrappers(part)
        for part in (header_hero, main_one, main_two)
        if part.strip()
    )
    js = _strip_document_wrappers(js)

    # Python owns all required document structure and closing tags.
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{str(blueprint.get('summary') or blueprint.get('project_name') or 'Website')[:180]}">
<title>{str(blueprint.get('project_name') or 'Website')[:100]}</title>
<style>
{css}
</style>
</head>
<body>
{body}
<script>
{js}
</script>
</body>
</html>
"""
    if len(html) > MAX_FILE_CHARS:
        raise CodeGenerationError("Generated index.html exceeded the file-size safety limit.")
    return {
        "files": {"index.html": html},
        "notes": ["Single index.html assembled from bounded CSS, HTML and JavaScript fragments."],
        "model": model_name,
        "file_count": 1,
        "total_characters": len(html),
        "generation_strategy": "single_file_deterministic_shell",
        "finish_reason": "stop",
    }


async def revise_source_file(
    filename: str,
    current_content: str,
    instruction: str,
    *,
    base_url: str | None = None,
    model: str | None = None,
    timeout_seconds: float | None = None,
) -> str:
    """Revise one existing source file using the configured OpenAI-compatible Qwen3 server."""
    endpoint = (
        base_url
        or os.getenv("WEBSITE_BUILDER_LLM_BASE_URL")
        or DEFAULT_BASE_URL
    ).rstrip("/")
    model_name = model or os.getenv("WEBSITE_BUILDER_LLM_MODEL") or DEFAULT_MODEL
    timeout = timeout_seconds or float(
        os.getenv("WEBSITE_BUILDER_LLM_TIMEOUT", "240")
    )

    if not filename or len(filename) > 240:
        raise CodeGenerationError("Invalid filename.")
    if not instruction or len(instruction.strip()) < 3:
        raise CodeGenerationError("Please provide a clear editing instruction.")
    if len(current_content) > MAX_FILE_CHARS:
        raise CodeGenerationError("The selected file is too large to revise.")

    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    language = {
        "html": "HTML", "htm": "HTML", "css": "CSS", "js": "JavaScript",
        "jsx": "JSX", "ts": "TypeScript", "tsx": "TSX", "py": "Python",
        "json": "JSON", "sql": "SQL",
    }.get(extension, extension or "plain text")

    prompt = f"""
You are a senior software engineer editing an existing project file.

FILE: {filename}
LANGUAGE: {language}

USER REQUEST:
{instruction.strip()}

CURRENT COMPLETE FILE:
<current_file>
{current_content}
</current_file>

RULES:
- Return the COMPLETE revised file, not a patch or partial snippet.
- Preserve existing functionality unless explicitly asked to change it.
- Make only changes needed to satisfy the request.
- Keep the existing framework, dependencies and conventions.
- Do not invent APIs, credentials, endpoints or dependencies.
- Do not add explanations or Markdown fences.
- Do not omit sections using placeholders.
- Return only revised source code.

/no_think
""".strip()

    async with httpx.AsyncClient(timeout=timeout) as client:
        revised = await _ask(
            client, endpoint, model_name, prompt,
            max_tokens=6000, timeout=timeout,
        )

    revised = _clean(revised)
    if not revised.strip():
        raise CodeGenerationError("Qwen3 returned an empty revised file.")
    if len(revised) > MAX_FILE_CHARS:
        raise CodeGenerationError("Revised file exceeded the file-size safety limit.")
    return revised
