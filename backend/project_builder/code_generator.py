"""Multi-file project generator for Tribal AI Website Builder (Phase 1).

Supported local Qwen3 targets:
- html_css_js: separated index.html, styles.css and app.js
- react + fastapi: React/Vite frontend and FastAPI backend scaffold

The existing public function signatures are preserved. Generated source is never
executed by this module; callers must validate and store it as source only.
"""
from __future__ import annotations

import asyncio
import html
import json
import os
import re
from typing import Any

import httpx

from backend.project_builder.generation_design_contract import build_generation_design_contract

DEFAULT_BASE_URL = "http://127.0.0.1:8081/v1"
DEFAULT_MODEL = "Qwen3-4B"
MAX_FILE_CHARS = 200_000
MAX_PROJECT_CHARS = 1_500_000


class CodeGenerationError(RuntimeError):
    """Raised when the configured model cannot produce a safe project."""


def _brief(value: Any, limit: int = 9000) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)[:limit]


def _clean(text: str) -> str:
    text = (text or "").strip()
    text = re.sub(r"^\s*```(?:[\w.+-]+)?\s*", "", text, flags=re.I)
    text = re.sub(r"\s*```\s*$", "", text)
    return text.strip()


def _strip_document_wrappers(fragment: str) -> str:
    fragment = re.sub(r"<!doctype\s+html\s*>", "", fragment, flags=re.I)
    fragment = re.sub(r"</?(?:html|head|body)\b[^>]*>", "", fragment, flags=re.I)
    return fragment.strip()


def _safe_project_name(value: Any) -> str:
    name = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(value or "tribal-ai-project").strip().lower())
    return name.strip("-")[:55] or "tribal-ai-project"


def _stack_id(value: Any) -> str:
    return str(value or "").strip().lower()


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
            {"role": "system", "content": "You are a senior software engineer. Return only complete source code for the requested file. No markdown fences or explanations."},
            {"role": "user", "content": prompt.rstrip() + "\n/no_think"},
        ],
        "temperature": 0.15,
        "max_tokens": max_tokens,
        "stream": False,
    }
    try:
        response = await client.post(f"{endpoint}/chat/completions", json=payload, timeout=timeout)
        response.raise_for_status()
        data = response.json()
    except httpx.TimeoutException as exc:
        raise CodeGenerationError(f"Qwen3 timed out after {timeout:g} seconds while generating a project file.") from exc
    except httpx.HTTPStatusError as exc:
        raise CodeGenerationError(f"Qwen3 returned HTTP {exc.response.status_code}: {exc.response.text[:500]}") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise CodeGenerationError(f"Could not contact Qwen3 at {endpoint}: {exc}") from exc

    try:
        choice = data["choices"][0]
        content = choice["message"].get("content", "")
        finish_reason = choice.get("finish_reason")
    except (KeyError, IndexError, TypeError) as exc:
        raise CodeGenerationError("Qwen3 returned an unexpected response format.") from exc
    if not isinstance(content, str) or not content.strip():
        raise CodeGenerationError("Qwen3 returned an empty source file.")
    if finish_reason == "length":
        raise CodeGenerationError("Qwen3 reached its token limit. Reduce the requested feature scope and try again.")
    content = _clean(content)
    if len(content) > MAX_FILE_CHARS:
        raise CodeGenerationError("A generated source file exceeded the 200 KB safety limit.")
    return content


def _base_prompt(blueprint: dict[str, Any], instructions: str, filename: str, language: str) -> str:
    target = "react_fastapi" if filename in {"src/App.jsx", "src/styles.css", "backend/app/routes.py"} else "html_css_js"
    design_contract = build_generation_design_contract(blueprint, target=target)
    return f"""Create the COMPLETE contents of `{filename}` for a real project.

PROJECT BLUEPRINT:
{_brief(blueprint)}

{design_contract}

ADDITIONAL USER INSTRUCTIONS:
{instructions[:5000] if instructions else 'Follow the blueprint exactly.'}

FILE LANGUAGE: {language}

QUALITY AND SAFETY REQUIREMENTS:
- Implement the requested core features, not just a static visual mockup.
- Use accessible semantic markup, responsive layouts, clear loading/empty/error states.
- Use maintainable components and readable names.
- Do not invent credentials, real payment processing, or claim that external services are connected.
- Never include secrets, eval, shell execution, or remote script injection.
- Do not use placeholder comments such as TODO or 'implement later' for requested features.
- Return only the complete file contents. No markdown fences or explanations.
""".strip()


async def _generate_html_project(
    client: httpx.AsyncClient, endpoint: str, model: str,
    blueprint: dict[str, Any], instructions: str, timeout: float,
) -> dict[str, str]:
    common = _base_prompt(blueprint, instructions, "", "")
    css_prompt = common + """

FILE: styles.css
Generate a complete polished stylesheet. Include responsive desktop/tablet/mobile layouts,
keyboard focus states, sensible design tokens, hover states and reduced-motion support.
Do not include HTML or markdown. CSS only."""
    body_prompt = common + """

FILE: index.html
Generate a complete semantic HTML document for the requested site. Link `styles.css` in
<head> and `app.js` immediately before </body>. Include all required sections, navigation,
forms and interactive controls. Use valid HTML5. Do not inline CSS or JavaScript."""
    js_prompt = common + """

FILE: app.js
Implement the interactions present in index.html: navigation/mobile menu, form validation,
tabs, filters, accordions and other visible controls as appropriate. Use safe DOM APIs,
progressive enhancement and clear user feedback. Do not use eval or inline HTML injection."""

    css, page, js = await asyncio.gather(
        _ask(client, endpoint, model, css_prompt, 2600, timeout),
        _ask(client, endpoint, model, body_prompt, 3500, timeout),
        _ask(client, endpoint, model, js_prompt, 1800, timeout),
    )
    page = page.strip()
    # Ensure the generated document loads the separated assets even if the model forgets.
    if not re.search(r"<link[^>]+href=[\"']styles\.css[\"']", page, flags=re.I):
        page = page.replace("</head>", '  <link rel="stylesheet" href="styles.css">\n</head>')
    if not re.search(r"<script[^>]+src=[\"']app\.js[\"']", page, flags=re.I):
        page = page.replace("</body>", '  <script src="app.js" defer></script>\n</body>')
    if "<!doctype" not in page.lower():
        page = "<!doctype html>\n" + page
    if "<html" not in page.lower():
        page = page.replace("<!doctype html>", "<!doctype html>\n<html lang=\"en\">") + "\n</html>"
    if "</html>" not in page.lower():
        page += "\n</html>"
    return {"index.html": page, "styles.css": css, "app.js": js}


def _react_scaffold(project_name: str) -> dict[str, str]:
    return {
        "package.json": json.dumps({
            "name": project_name, "private": True, "version": "1.0.0", "type": "module",
            "scripts": {"dev": "vite --host 0.0.0.0", "build": "vite build", "preview": "vite preview --host 0.0.0.0"},
            "dependencies": {"react": "^18.3.1", "react-dom": "^18.3.1"},
            "devDependencies": {"@vitejs/plugin-react": "^4.3.4", "vite": "^5.4.11"},
        }, indent=2),
        "index.html": '<!doctype html>\n<html lang="en"><head><meta charset="UTF-8"/><meta name="viewport" content="width=device-width, initial-scale=1.0"/><meta name="theme-color" content="#101827"/><title>' + html.escape(project_name) + '</title></head><body><div id="root"></div><script type="module" src="/src/main.jsx"></script></body></html>\n',
        "vite.config.js": 'import { defineConfig } from "vite";\nimport react from "@vitejs/plugin-react";\nexport default defineConfig({ plugins: [react()], server: { host: "0.0.0.0", port: 5173 } });\n',
        "src/main.jsx": 'import React from "react";\nimport { createRoot } from "react-dom/client";\nimport App from "./App.jsx";\nimport "./styles.css";\n\ncreateRoot(document.getElementById("root")).render(<React.StrictMode><App /></React.StrictMode>);\n',
        "src/api.js": 'const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";\n\nexport async function apiRequest(path, options = {}) {\n  const response = await fetch(`${API_BASE_URL}${path}`, {\n    headers: { "Content-Type": "application/json", ...(options.headers || {}) },\n    ...options,\n  });\n  const contentType = response.headers.get("content-type") || "";\n  const data = contentType.includes("application/json") ? await response.json() : await response.text();\n  if (!response.ok) throw new Error(data?.detail || data?.message || `Request failed (${response.status})`);\n  return data;\n}\n',
        "backend/requirements.txt": "fastapi>=0.110,<1.0\nuvicorn[standard]>=0.27,<1.0\npydantic>=2.6,<3.0\npython-dotenv>=1.0,<2.0\n",
        "backend/app/__init__.py": "",
        "backend/app/main.py": 'from fastapi import FastAPI\nfrom fastapi.middleware.cors import CORSMiddleware\nfrom app.routes import router\n\napp = FastAPI(title="' + project_name + '", version="1.0.0")\napp.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])\napp.include_router(router, prefix="/api")\n\n@app.get("/health")\ndef health():\n    return {"status": "ok", "service": "api"}\n',
        "backend/app/routes.py": 'from fastapi import APIRouter\n\nrouter = APIRouter()\n\n@router.get("/health")\ndef api_health():\n    return {"status": "ok"}\n',
        ".env.example": "VITE_API_BASE_URL=http://localhost:8000\n",
        ".gitignore": "node_modules/\ndist/\n.venv/\n__pycache__/\n.env\n*.py[cod]\n",
    }


async def _generate_react_fastapi_project(
    client: httpx.AsyncClient, endpoint: str, model: str,
    blueprint: dict[str, Any], instructions: str, timeout: float,
) -> dict[str, str]:
    project_name = _safe_project_name(blueprint.get("project_name"))
    files = _react_scaffold(project_name)
    app_prompt = _base_prompt(blueprint, instructions, "src/App.jsx", "React JSX") + """

Build the complete application UI as a React functional component. Import `apiRequest`
from `./api.js` when calling the backend. Use React hooks. Implement the actual requested
features and sensible loading, empty and error states. Do not include CSS in this file.
Export the main component as default. The project uses React 18 and Vite."""
    styles_prompt = _base_prompt(blueprint, instructions, "src/styles.css", "CSS") + """

Create the complete responsive design system and stylesheet for the React application.
Style all components/classes used in App.jsx. Include mobile layouts, accessible focus
states and reduced-motion support. CSS only."""
    routes_prompt = _base_prompt(blueprint, instructions, "backend/app/routes.py", "Python / FastAPI") + """

Create a working FastAPI router for the application's requested features. Import APIRouter
from fastapi. Define `router = APIRouter()`. Add practical typed request/response models and
REST endpoints matching the UI's use cases. Use an in-memory store only for demo data if
persistence is not specified; clearly keep this replaceable. Never fake authentication or
payments. Return JSON-compatible values. Do not create the FastAPI app here."""

    app_code, styles, routes = await asyncio.gather(
        _ask(client, endpoint, model, app_prompt, 4200, timeout),
        _ask(client, endpoint, model, styles_prompt, 3000, timeout),
        _ask(client, endpoint, model, routes_prompt, 3000, timeout),
    )
    files["src/App.jsx"] = app_code
    files["src/styles.css"] = styles
    files["backend/app/routes.py"] = routes
    files["README.md"] = f"""# {project_name}\n\n{blueprint.get('summary', 'Generated application')}\n\n## Requirements\n- Node.js 18+ and npm\n- Python 3.10+\n\n## Run the frontend\n```bash\nnpm install\nnpm run dev\n```\n\n## Run the backend\n```bash\ncd backend\npython -m venv .venv\n# Windows: .venv\\Scripts\\activate\n# macOS/Linux: source .venv/bin/activate\npip install -r requirements.txt\nuvicorn app.main:app --reload --port 8000\n```\n\nFrontend: http://localhost:5173  \nAPI: http://localhost:8000  \nHealth: http://localhost:8000/health\n\nCopy `.env.example` to `.env` if you need to change the API URL. Do not commit secrets.\n"""
    return files


async def generate_project_files(
    blueprint: dict[str, Any],
    user_instructions: str = "",
    *,
    base_url: str | None = None,
    model: str | None = None,
    timeout_seconds: float | None = None,
) -> dict[str, Any]:
    """Generate a multi-file source project for supported local Qwen3 stacks."""
    if not isinstance(blueprint, dict):
        raise CodeGenerationError("Project blueprint must be an object.")
    endpoint = (base_url or os.getenv("WEBSITE_BUILDER_LLM_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    model_name = model or os.getenv("WEBSITE_BUILDER_LLM_MODEL") or DEFAULT_MODEL
    timeout = timeout_seconds or float(os.getenv("WEBSITE_BUILDER_LLM_TIMEOUT", "360"))
    frontend = _stack_id(blueprint.get("frontend"))
    backend = _stack_id(blueprint.get("backend"))

    async with httpx.AsyncClient(timeout=timeout) as client:
        if frontend == "html_css_js":
            files = await _generate_html_project(client, endpoint, model_name, blueprint, user_instructions, timeout)
            strategy = "multi_file_html_css_js"
        elif frontend == "react" and backend == "fastapi":
            files = await _generate_react_fastapi_project(client, endpoint, model_name, blueprint, user_instructions, timeout)
            strategy = "multi_file_react_vite_fastapi"
        else:
            raise CodeGenerationError(
                f"Local Qwen3 generation currently supports HTML/CSS/JavaScript and React + FastAPI. "
                f"This blueprint requests frontend='{frontend}' and backend='{backend}'. "
                "Use WEBSITE_GENERATOR_PROVIDER=v0 for the other catalog stacks while their local templates are added."
            )

    if not files:
        raise CodeGenerationError("The generator returned an empty project.")
    total = sum(len(value.encode("utf-8")) for value in files.values())
    if total > MAX_PROJECT_CHARS:
        raise CodeGenerationError("Generated project exceeded the 1.5 MB project safety limit.")
    return {
        "files": files,
        "notes": ["Generated as a multi-file project with separate frontend assets and a runnable scaffold."],
        "model": model_name,
        "file_count": len(files),
        "total_characters": sum(len(value) for value in files.values()),
        "generation_strategy": strategy,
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
    """Revise one existing source file while preserving the existing API contract."""
    endpoint = (base_url or os.getenv("WEBSITE_BUILDER_LLM_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    model_name = model or os.getenv("WEBSITE_BUILDER_LLM_MODEL") or DEFAULT_MODEL
    timeout = timeout_seconds or float(os.getenv("WEBSITE_BUILDER_LLM_TIMEOUT", "240"))
    if not filename or len(filename) > 240:
        raise CodeGenerationError("Invalid filename.")
    if not instruction or len(instruction.strip()) < 3:
        raise CodeGenerationError("Please provide a clear editing instruction.")
    if len(current_content) > MAX_FILE_CHARS:
        raise CodeGenerationError("The selected file is too large to revise.")
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    language = {"html": "HTML", "css": "CSS", "js": "JavaScript", "jsx": "JSX", "ts": "TypeScript", "tsx": "TSX", "py": "Python", "json": "JSON", "sql": "SQL"}.get(extension, extension or "plain text")
    prompt = f"""You are editing an existing project file.
FILE: {filename}
LANGUAGE: {language}
USER REQUEST: {instruction.strip()}
CURRENT COMPLETE FILE:
<current_file>
{current_content}
</current_file>
RULES:
- Return the COMPLETE revised file, not a patch.
- Preserve existing functionality unless explicitly asked to change it.
- Keep the framework, dependencies and conventions unchanged.
- Do not invent credentials, APIs or dependencies.
- Do not omit sections using placeholders.
- Return only source code, without markdown fences or explanations.
/no_think"""
    async with httpx.AsyncClient(timeout=timeout) as client:
        revised = await _ask(client, endpoint, model_name, prompt, 6000, timeout)
    if not revised.strip():
        raise CodeGenerationError("Qwen3 returned an empty revised file.")
    return revised
