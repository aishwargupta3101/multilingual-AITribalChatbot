"""Project-level completeness checks for generated Website Builder output.

These checks are static only. They never install dependencies or execute code.
"""
from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any, Mapping

MAX_PROJECT_FILES = 200
MAX_PROJECT_CHARS = 10_000_000

_SINGLE_HTML_PATHS = {"index.html"}
_MULTI_FILE_ENTRYPOINTS = {
    "index.html",
    "package.json",
    "src/main.js",
    "src/main.jsx",
    "src/main.ts",
    "src/main.tsx",
    "src/app.js",
    "src/app.jsx",
    "src/app.ts",
    "src/app.tsx",
    "app/page.js",
    "app/page.jsx",
    "app/page.ts",
    "app/page.tsx",
    "pages/index.js",
    "pages/index.jsx",
    "pages/index.ts",
    "pages/index.tsx",
    "main.py",
}


def validate_project_completeness(
    files: Mapping[str, Any],
    output_format: str = "multi_file",
) -> dict[str, Any]:
    """Check basic project shape and completeness without executing source."""
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    if not isinstance(files, Mapping) or not files:
        return {
            "valid": False,
            "errors": [{"file": "", "message": "Generated project is empty."}],
            "warnings": [],
        }

    if output_format not in {"single_html", "multi_file"}:
        return {
            "valid": False,
            "errors": [{"file": "", "message": "Unsupported project output format."}],
            "warnings": [],
        }

    normalized: dict[str, str] = {}
    total_chars = 0
    for raw_path, content in files.items():
        path = str(raw_path).replace("\\", "/")
        key = path.lower()
        if key in normalized:
            errors.append({
                "file": path,
                "message": "Duplicate file path after case normalization.",
            })
            continue
        normalized[key] = path
        if not isinstance(content, str):
            errors.append({"file": path, "message": "Project file content must be text."})
            continue
        total_chars += len(content)

    if len(files) > MAX_PROJECT_FILES:
        errors.append({
            "file": "",
            "message": f"Project contains more than {MAX_PROJECT_FILES} files.",
        })
    if total_chars > MAX_PROJECT_CHARS:
        errors.append({
            "file": "",
            "message": f"Project exceeds the {MAX_PROJECT_CHARS:,}-character size limit.",
        })

    if output_format == "single_html":
        if len(files) != 1 or set(normalized) != _SINGLE_HTML_PATHS:
            errors.append({
                "file": "",
                "message": "Single-file output must contain exactly one index.html file.",
            })
        else:
            html = files[next(iter(files))]
            if not html.strip():
                errors.append({"file": "index.html", "message": "index.html is empty."})
            elif "<html" not in html.lower() and "<!doctype html" not in html.lower():
                errors.append({
                    "file": "index.html",
                    "message": "index.html does not contain an HTML document declaration.",
                })
    else:
        if len(files) < 2:
            errors.append({
                "file": "",
                "message": "Multi-file output must contain at least two files.",
            })
        paths = set(normalized)
        if not paths.intersection(_MULTI_FILE_ENTRYPOINTS):
            errors.append({
                "file": "",
                "message": "Multi-file project is missing a recognized application entrypoint or package manifest.",
            })
        if "readme.md" not in paths:
            warnings.append({
                "file": "README.md",
                "message": "Project has no README.md usage or setup instructions.",
            })
        if not any(path.startswith(("tests/", "__tests__/")) for path in paths):
            warnings.append({
                "file": "tests/",
                "message": "No automated test files were generated.",
            })

    return {"valid": not errors, "errors": errors, "warnings": warnings}
