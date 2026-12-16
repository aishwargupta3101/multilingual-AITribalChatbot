from pathlib import Path
import ast
import re

root = Path.cwd()
v0_path = root / "backend" / "project_builder" / "v0_client.py"
ui_path = root / "frontend" / "views" / "website_builder.py"
if not v0_path.is_file() or not ui_path.is_file():
    raise SystemExit("Run this script from the Tribal AI project root.")

v0 = v0_path.read_text(encoding="utf-8")
ui = ui_path.read_text(encoding="utf-8")
if "\nimport re\n" not in v0:
    v0 = v0.replace("import os\n", "import os\nimport re\n", 1)

a = v0.index("def _build_system_prompt(")
b = v0.index("\ndef _build_user_prompt(", a)
new_system = """def _build_system_prompt(blueprint: dict[str, Any]) -> str:
    return (
        "You are the single-file website generator for Tribal AI.\\n\\n"
        "ABSOLUTE OUTPUT CONTRACT:\\n"
        "- Return exactly ONE file named index.html.\\n"
        "- Put all HTML, CSS and JavaScript in that file.\\n"
        "- Inline all CSS in <style> tags and JavaScript in <script> tags.\\n"
        "- Use semantic HTML, responsive CSS and vanilla JavaScript only.\\n"
        "- Do not create React, Next.js, Vue, Angular, TypeScript, JSX, TSX, "
        "package.json, README, build configuration, or any additional files.\\n"
        "- Do not reference local CSS, JS, image, font, or other project files.\\n"
        "- Remote image URLs and remote web fonts are allowed; provide fallbacks.\\n"
        "- The website must run by double-clicking index.html on Windows.\\n"
        "- It must not require npm, Node.js, a terminal, a server or installation.\\n\\n"
        "FUNCTIONALITY:\\n"
        "- Implement requested frontend interactions using vanilla JavaScript.\\n"
        "- Shopping carts may persist demo state using localStorage.\\n"
        "- Search, filters, sorting, tabs, menus, accordions and form feedback must work.\\n"
        "- Never claim frontend-only code performs real authentication, payments, "
        "database writes, email delivery or multi-user order processing.\\n"
        "- Show a clearly labelled demo interaction where a requested feature needs "
        "a server. Never put secrets or API keys in the HTML.\\n\\n"
        "DESIGN:\\n"
        "- Create a polished, distinctive, commercial-quality responsive website.\\n"
        "- Use professional typography, spacing, colors, real content and useful imagery.\\n"
        "- Include accessible controls, mobile navigation and a complete footer.\\n"
        "- Avoid generic repeated cards and placeholder text.\\n\\n"
        "Ignore any framework selection in the planning step. Return only index.html."
    )
"""
v0 = v0[:a] + new_system + v0[b:]

ret = v0.index("    return prompt", v0.index("def _build_user_prompt("))
v0 = v0[:ret] + """    prompt += (
        "\\n\\nMANDATORY OUTPUT: exactly one index.html file. Inline all CSS "
        "and JavaScript. No React, JSX, TSX, package.json, README, or other "
        "files. It must run by opening index.html directly in a browser."
    )

""" + v0[ret:]

pos = v0.index("\nasync def generate_with_v0(")
helper = """
def _require_single_html_file(files: dict[str, str]) -> dict[str, str]:
    if not isinstance(files, dict) or not files:
        raise V0APIError("v0 did not return a website file.")

    html_candidates = [
        (path, body) for path, body in files.items()
        if isinstance(path, str) and path.lower().endswith((".html", ".htm"))
        and isinstance(body, str) and body.strip()
    ]
    if not html_candidates:
        returned = ", ".join(list(files.keys())[:12])
        raise V0APIError(
            "v0 returned a framework/multi-file project instead of one index.html. "
            f"Returned files: {returned or 'none'}. Please regenerate."
        )

    chosen = next(
        (item for item in html_candidates
         if item[0].replace("\\\\\\\\", "/").lower() == "index.html"),
        html_candidates[0] if len(html_candidates) == 1 else None,
    )
    if chosen is None:
        raise V0APIError(
            "v0 returned multiple HTML pages but no root index.html. "
            "A single-file homepage cannot be selected safely."
        )

    html = chosen[1]
    refs = re.findall(
        r"(?:src|href)\\s*=\\s*['\\\"]([^'\\\"]+)['\\\"]",
        html,
        flags=re.IGNORECASE,
    )
    local_refs = [
        ref for ref in refs
        if not ref.startswith((
            "https://", "http://", "//", "data:", "#", "mailto:", "tel:", "javascript:"
        ))
    ]
    if local_refs:
        raise V0APIError(
            "The generated HTML references separate local assets: "
            + ", ".join(local_refs[:5])
            + ". Regenerate with inline CSS/JavaScript and embedded or remote images."
        )

    return {"index.html": html}

"""
v0 = v0[:pos] + helper + v0[pos:]

old_fetch = """        files = await _wait_for_project_files(
            client,
            chat_id,
        )
    if not files:"""
new_fetch = """        files = await _wait_for_project_files(
            client,
            chat_id,
        )

    files = _require_single_html_file(files)

    if not files:"""
if old_fetch not in v0:
    raise SystemExit("Could not locate v0 file retrieval block; no files changed.")
v0 = v0.replace(old_fetch, new_fetch, 1)

start = ui.index('                files = _source_file_map(files)')
end = ui.index('\n    with tabs[1]:', start)
new_display = """                files = _source_file_map(files)
                html_content = files.get("index.html") if files else None

                if html_content:
                    st.success(
                        "Your single-file website is ready. HTML, CSS and JavaScript "
                        "are included together."
                    )
                    code_tab, preview_tab = st.tabs(["</> index.html", "🌐 Live preview"])

                    with code_tab:
                        st.caption(
                            "Download this one file and open it directly in Chrome or "
                            "Edge. No Node.js, npm, ZIP extraction or terminal required."
                        )
                        st.code(
                            html_content,
                            language="html",
                            line_numbers=True,
                            wrap_lines=False,
                        )
                        st.download_button(
                            "⬇️ Download Website (index.html)",
                            data=html_content,
                            file_name="index.html",
                            mime="text/html",
                            key=f"wb_download_{project_id}_single_html",
                            use_container_width=True,
                        )

                    with preview_tab:
                        st.caption(
                            "Preview runs in an isolated browser component. It does "
                            "not require the v0 preview proxy or Docker preview."
                        )
                        st.components.v1.html(
                            html_content,
                            height=760,
                            scrolling=True,
                        )

                    st.info(
                        "This is a standalone frontend. Browser-side interactions "
                        "work locally, but real accounts, shared database records, "
                        "secure payments and server-side order processing require "
                        "a backend integration."
                    )
                else:
                    st.error(
                        "The project was saved, but it did not contain the required "
                        "single index.html file. No multi-file project was presented "
                        "as a runnable website. Please regenerate."
                    )
"""
ui = ui[:start] + new_display + ui[end:]

ui = ui.replace(
    "Describe your idea, review an AI-generated blueprint, and generate a starter project with source files saved to your account.",
    "Describe your idea and generate one complete HTML file with built-in styling, interactions and live preview."
)
ui = ui.replace("04. Generate source code", "04. Generate your single-file website")
ui = ui.replace(
    "Create a starter project from the approved blueprint. Generated files are saved to your project workspace; they are not executed automatically.",
    "Generate one self-contained index.html file. Download it and open it directly in your browser."
)
ui = ui.replace(
    "🤖 Generating project files with the local coding model. This may take a few minutes...",
    "🤖 Generating your single-file website with v0. This may take a few minutes..."
)

ast.parse(v0)
ast.parse(ui)

# Preserve the user's current files before applying the validated changes.
import shutil
shutil.copy2(v0_path, v0_path.with_suffix(v0_path.suffix + ".bak"))
shutil.copy2(ui_path, ui_path.with_suffix(ui_path.suffix + ".bak"))

v0_path.write_text(v0, encoding="utf-8")
ui_path.write_text(ui, encoding="utf-8")
print("Updated v0_client.py and website_builder.py.")
print("Both files passed Python syntax validation.")
print("The output is one index.html and preview is embedded in Streamlit.")
