"""Static functional-readiness audit for generated Website Builder projects.

This module inspects source text only. It never runs generated code, starts a browser,
or claims that an integration works at runtime.
"""
from __future__ import annotations

import json
import re
from pathlib import PurePosixPath
from typing import Any, Mapping
from urllib.parse import unquote, urlsplit


def _normalized_files(files: Mapping[str, Any]) -> dict[str, str]:
    normalized: dict[str, str] = {}
    for raw_path, content in files.items():
        path = str(raw_path).replace("\\", "/").lstrip("./")
        if isinstance(content, str):
            normalized[path] = content
    return normalized


def _local_asset_path(reference: str) -> str | None:
    value = unquote((reference or "").strip())
    if not value or value.startswith(("#", "//")):
        return None
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc:
        return None
    path = parsed.path
    if not path or path.startswith("/"):
        return None
    return str(PurePosixPath(path))


def audit_generated_project(
    files: Mapping[str, Any],
    output_format: str = "multi_file",
) -> dict[str, Any]:
    """Return diagnostic checks for project entrypoints and common UI wiring."""
    source = _normalized_files(files if isinstance(files, Mapping) else {})
    issues: list[dict[str, str]] = []
    html_files = {p: c for p, c in source.items() if p.lower().endswith((".html", ".htm"))}
    all_text = "\n".join(source.values())
    lowered_paths = {p.lower() for p in source}

    def issue(severity: str, code: str, file: str, message: str) -> None:
        issues.append({
            "severity": severity,
            "code": code,
            "file": file or "(project)",
            "message": message,
        })

    # Entrypoint / framework scaffold
    if output_format == "single_html":
        if "index.html" not in source:
            issue("error", "missing_single_file_entrypoint", "index.html",
                  "Single-file output must contain a root index.html.")
    else:
        has_entry = any(p.lower() in {
            "index.html", "src/main.jsx", "src/main.tsx", "src/app.jsx",
            "src/app.tsx", "app/page.tsx", "app/page.jsx",
            "src/app/page.tsx", "src/app/page.jsx", "pages/index.tsx",
            "pages/index.jsx",
        } for p in source)
        if not has_entry:
            issue("warning", "entrypoint_not_recognized", "",
                  "No common HTML, React, or Next.js entrypoint was recognized.")

    # HTML markup checks
    form_count = button_count = link_count = script_count = 0
    for filename, content in html_files.items():
        lowered = content.lower()
        ids = set(re.findall(r'\bid\s*=\s*["\']([^"\']+)["\']', content, flags=re.I))
        form_tags = re.findall(r"<form\b([^>]*)>", content, flags=re.I)
        form_count += len(form_tags)
        button_tags = re.findall(r"<button\b([^>]*)>(.*?)</button\s*>", content, flags=re.I | re.S)
        button_count += len(button_tags)
        anchors = re.findall(r"<a\b([^>]*)>(.*?)</a\s*>", content, flags=re.I | re.S)
        link_count += len(anchors)
        scripts = re.findall(r"<script\b([^>]*)>", content, flags=re.I)
        script_count += len(scripts)

        for attrs, _inner in button_tags:
            if re.search(r'\btype\s*=', attrs, flags=re.I) is None and re.search(r"<form\b", content, flags=re.I):
                issue("warning", "button_type_implicit", filename,
                      "A button in a document containing forms has no explicit type; set type='button' or type='submit'.")

        for attrs, inner in anchors:
            href_match = re.search(r'\bhref\s*=\s*["\']([^"\']*)["\']', attrs, flags=re.I)
            if not href_match:
                issue("warning", "anchor_without_href", filename,
                      "An anchor has no href and may not provide keyboard-accessible navigation.")
                continue
            href = href_match.group(1).strip()
            if href == "#":
                issue("warning", "placeholder_anchor", filename,
                      "A link uses href='#'; replace it with a real destination or a button.")
            elif href.startswith("#") and len(href) > 1 and href[1:] not in ids:
                issue("warning", "missing_fragment_target", filename,
                      f"Link target '{href}' does not match an id in this HTML file.")

        # Forms should either submit natively or have a visible JavaScript handler.
        js_handles_submit = bool(re.search(
            r'(?:addEventListener\s*\(\s*["\']submit|onSubmit\s*=|onsubmit\s*=)',
            all_text, flags=re.I,
        ))
        for attrs in form_tags:
            has_action = re.search(r'\baction\s*=\s*["\'][^"\']+["\']', attrs, flags=re.I)
            if not has_action and not js_handles_submit:
                issue("warning", "form_without_submission_path", filename,
                      "A form has no action or recognizable submit handler. Verify that it provides user feedback and handles submission.")

        # Validate references that are clearly local assets or local HTML pages.
        for tag, tag_attrs, attr, ref in re.findall(
            r'<(script|img|source|video|audio|link|a)\b([^>]*)\b(src|href|poster)\s*=\s*["\']([^"\']*)["\']',
            content, flags=re.I,
        ):
            # This regex's groups are (tag, attrs, attr, ref); keep only clear local file refs.
            ref_path = _local_asset_path(ref)
            if not ref_path:
                continue
            tag_lower = tag.lower()
            attr_lower = attr.lower()
            is_asset = (
                (tag_lower in {"script", "img", "source", "video", "audio"} and attr_lower in {"src", "poster"})
                or (tag_lower == "link" and re.search(r'\brel\s*=\s*["\'](?:stylesheet|icon|manifest)["\']', tag_attrs, flags=re.I))
                or (tag_lower == "a" and ref_path.lower().endswith((".html", ".htm")))
            )
            if is_asset and ref_path.lower() not in lowered_paths:
                issue("warning", "missing_local_reference", filename,
                      f"Local file reference '{ref_path}' was not found in the generated project.")

        for img_attrs in re.findall(r"<img\b([^>]*)>", content, flags=re.I):
            if re.search(r'\balt\s*=', img_attrs, flags=re.I) is None:
                issue("warning", "image_missing_alt", filename,
                      "An image has no alt attribute; add descriptive alternative text or alt='' for decorative images.")

    # React/Vite scaffold checks
    package = source.get("package.json")
    if package:
        try:
            package_data = json.loads(package)
        except (ValueError, TypeError):
            package_data = {}
        scripts = package_data.get("scripts", {}) if isinstance(package_data, dict) else {}
        if isinstance(package_data, dict) and "react" in (package_data.get("dependencies") or {}):
            if not any(name in source for name in ("src/main.jsx", "src/main.tsx")):
                issue("warning", "react_entry_missing", "src/main.jsx",
                      "React dependency exists but no common src/main entrypoint was found.")
            if not isinstance(scripts, dict) or not any(k in scripts for k in ("dev", "build")):
                issue("warning", "package_scripts_missing", "package.json",
                      "React project has no recognizable dev or build script.")

    if form_count == 0 and html_files:
        issue("info", "no_html_forms_detected", "",
              "No HTML forms were detected. This is informational and may be expected for this project.")

    severities = [item["severity"] for item in issues]
    error_count = severities.count("error")
    warning_count = severities.count("warning")
    return {
        "status": "needs_attention" if error_count or warning_count else "no_static_issues_found",
        "scope": "static_source_inspection",
        "summary": {
            "files_scanned": len(source),
            "html_files": len(html_files),
            "forms_detected": form_count,
            "buttons_detected": button_count,
            "links_detected": link_count,
            "script_tags_detected": script_count,
            "errors": error_count,
            "warnings": warning_count,
            "information": severities.count("info"),
        },
        "issues": issues,
        "limitations": [
            "This audit reads source code only; it does not execute generated code.",
            "It does not prove that buttons, forms, APIs, authentication, payments, or database operations work.",
            "A browser-based manual or automated runtime test is still required before deployment.",
        ],
    }
