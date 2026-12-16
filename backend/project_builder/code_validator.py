
"""
Static validator for Tribal AI Website Builder generated files.

Validates:
- Safe relative file paths
- Text content and file size
- Python syntax
- JSON syntax
- Basic HTML document structure

Never executes generated code.
"""

from __future__ import annotations

import ast
import json
import re

from pathlib import PurePosixPath
from typing import Mapping, Any


MAX_FILE_CHARS = 2_000_000


def _safe_relative_path(name: str) -> bool:
    """Reject absolute paths and directory traversal."""

    if not isinstance(name, str) or not name.strip():
        return False

    normalized = name.replace("\\", "/")
    path = PurePosixPath(normalized)

    if normalized.startswith("/"):
        return False

    if re.match(r"^[a-zA-Z]:", normalized):
        return False

    if ".." in path.parts:
        return False

    if not path.parts:
        return False

    if any(part in ("", ".") for part in path.parts):
        return False

    return True


def validate_generated_files(
    files: Mapping[str, Any],
) -> dict[str, Any]:
    """
    Validate generated project files.

    Returns:
        {
            "valid": bool,
            "errors": list,
            "warnings": list
        }
    """

    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    if not isinstance(files, Mapping) or not files:
        return {
            "valid": False,
            "errors": [
                {
                    "file": "",
                    "message": "No generated files found.",
                }
            ],
            "warnings": [],
        }

    for raw_name, content in files.items():

        name = str(raw_name).replace("\\", "/")

        # Validate filename.
        if not _safe_relative_path(name):
            errors.append({
                "file": name,
                "message": "Unsafe relative file path.",
            })
            continue

        # Validate content type.
        if not isinstance(content, str):
            errors.append({
                "file": name,
                "message": "File content must be text.",
            })
            continue

        # Validate file size.
        if len(content) > MAX_FILE_CHARS:
            errors.append({
                "file": name,
                "message": (
                    f"File exceeds the maximum allowed size "
                    f"of {MAX_FILE_CHARS:,} characters."
                ),
            })
            continue

        suffix = PurePosixPath(name).suffix.lower()

        try:

            # Python syntax validation.
            if suffix == ".py":

                ast.parse(
                    content,
                    filename=name,
                )

            # JSON validation.
            elif suffix == ".json":

                json.loads(content)

            # Basic HTML validation.
            elif suffix in {".html", ".htm"}:

                lowered = content.lower()

                if (
                    "<html" not in lowered
                    and "<!doctype html" not in lowered
                ):
                    warnings.append({
                        "file": name,
                        "message": (
                            "HTML document has no HTML or "
                            "DOCTYPE declaration."
                        ),
                    })

                opening_scripts = len(
                    re.findall(r"<script\b", lowered)
                )

                closing_scripts = len(
                    re.findall(r"</script\s*>", lowered)
                )

                if opening_scripts > closing_scripts:
                    warnings.append({
                        "file": name,
                        "message": (
                            "Possible unclosed script element."
                        ),
                    })

                opening_styles = len(
                    re.findall(r"<style\b", lowered)
                )

                closing_styles = len(
                    re.findall(r"</style\s*>", lowered)
                )

                if opening_styles > closing_styles:
                    warnings.append({
                        "file": name,
                        "message": (
                            "Possible unclosed style element."
                        ),
                    })

            # JavaScript and TypeScript require a proper compiler
            # or parser; do not reject them using brace counting.
            elif suffix in {
                ".js",
                ".jsx",
                ".ts",
                ".tsx",
                ".mjs",
                ".cjs",
            }:

                warnings.append({
                    "file": name,
                    "message": (
                        "JavaScript/TypeScript has not been "
                        "compiler-checked."
                    ),
                })

            # CSS validation requires a dedicated CSS parser.
            elif suffix == ".css":

                warnings.append({
                    "file": name,
                    "message": (
                        "CSS has not been parser-checked."
                    ),
                })

        except SyntaxError as exc:

            errors.append({
                "file": name,
                "message": (
                    f"Python syntax error at line {exc.lineno}: "
                    f"{exc.msg}"
                ),
            })

        except json.JSONDecodeError as exc:

            errors.append({
                "file": name,
                "message": (
                    f"Invalid JSON at line {exc.lineno}, "
                    f"column {exc.colno}: {exc.msg}"
                ),
            })

        except Exception as exc:

            errors.append({
                "file": name,
                "message": (
                    f"Validation error: {type(exc).__name__}: {exc}"
                ),
            })

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }


# ---------------------------------------------------------
# QUICK LOCAL TEST
# ---------------------------------------------------------

if __name__ == "__main__":

    test_files = {
        "index.html": """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Test Website</title>
        </head>
        <body>
            <h1>Hello Tribal AI</h1>
        </body>
        </html>
        """,

        "data.json": '{"name": "Tribal AI"}',

        "example.py": "print('Hello Tribal AI')",
    }

    result = validate_generated_files(test_files)

    print("VALIDATION RESULT")
    print(result)

    if result["valid"]:
        print("SUCCESS: All test files passed validation.")
    else:
        print("FAILED: Validation errors found.")
