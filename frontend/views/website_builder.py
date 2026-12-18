import os
import json
import io
import html as html_lib
import zipfile
import time
import requests
import streamlit as st

API_BASE = (
    os.getenv("BACKEND_URL")
    or os.getenv("TRIBAL_API_BASE_URL")
    or "http://127.0.0.1:8000"
).rstrip("/")

BASE_URL = f"{API_BASE}/api/v1/website-builder"
STACKS_URL = f"{BASE_URL}/stacks"
AI_PLAN_URL = f"{BASE_URL}/ai-plan"
GENERATE_URL = f"{BASE_URL}/projects/generate"
PROJECTS_URL = f"{BASE_URL}/projects"
PROJECT_FILE_URL = f"{PROJECTS_URL}/{{project_id}}/files"
PROJECT_EDIT_URL = f"{PROJECTS_URL}/{{project_id}}/edit"
PROJECT_PREVIEW_URL = f"{PROJECTS_URL}/{{project_id}}/preview"
DOCKER_PREVIEW_URL = f"{PROJECTS_URL}/{{project_id}}/docker-preview"
FUNCTIONAL_AUDIT_URL = f"{PROJECTS_URL}/{{project_id}}/functional-audit"


def _safe_html(value):
    """Escape dynamic values before placing them in trusted Streamlit HTML."""
    return html_lib.escape(str(value or ""), quote=True)


def apply_design():
    st.markdown("""
    <style>
    .stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"]{background:#fff!important;color:#173e29!important}
    [data-testid="stMainBlockContainer"]{max-width:1250px;padding-top:2rem;padding-bottom:4rem}
    .stApp h1,.stApp h2,.stApp h3,.stApp p,.stApp label{color:#173e29}
    @keyframes float{0%,100%{transform:translateY(0)}50%{transform:translateY(-12px)}}
    .wb-hero{position:relative;overflow:hidden;padding:38px;border-radius:24px;background:linear-gradient(120deg,#edf8f0,#fff 55%,#e5f4e9);border:1px solid #d9ebdd;box-shadow:0 15px 40px #255b3a12;margin-bottom:26px}
    .wb-badge{display:inline-block;background:#dff1e3;color:#245b3b;padding:7px 14px;border-radius:30px;font-size:12px;font-weight:700;margin-bottom:14px}
    .wb-title{font-size:clamp(30px,4vw,43px);font-weight:800;color:#173e29;letter-spacing:-1px}
    .wb-description{color:#607568;font-size:14px;line-height:1.7;margin-top:10px;max-width:700px}
    .wb-icon{font-size:58px;animation:float 4s ease-in-out infinite}
    .wb-heading{font-size:21px;font-weight:750;color:#173e29;margin:25px 0 5px}\n    [data-testid="stRadio"] [role="radiogroup"]{gap:10px}\n    [data-testid="stRadio"] label{background:#f3f8f4;border:1px solid #dcebe0;border-radius:12px;padding:10px 14px}\n    [data-testid="stRadio"] label:has(input:checked){background:#e4f3e8;border-color:#3c8658}
    .wb-sub{font-size:13px;color:#718278;margin-bottom:16px}
    .wb-card{background:linear-gradient(145deg,#fff,#f0f8f2);border:1px solid #dcebe0;border-radius:18px;padding:20px;min-height:120px;box-shadow:8px 8px 18px #1f4e3110;margin-bottom:12px}
    .wb-card-icon{font-size:28px;margin-bottom:10px}.wb-card-title{font-size:15px;font-weight:750;color:#245b3b}.wb-card-sub{font-size:12px;color:#7b8c80;margin-top:5px}
    .stApp textarea,.stApp input{background:#fff!important;color:#173e29!important;border:1px solid #d7e6db!important;border-radius:12px!important}
    [data-baseweb="select"]>div{background:#fff!important;border-color:#d7e6db!important;border-radius:11px!important}
    [data-baseweb="select"] *{color:#173e29!important}
    .stApp div[data-testid="stButton"] button,.stApp div[data-testid="stDownloadButton"] button{background:linear-gradient(120deg,#28633f,#438957)!important;color:#fff!important;border:0!important;border-radius:12px!important;font-weight:700!important;min-height:44px}
    .wb-result{background:linear-gradient(135deg,#f0f8f2,#fff);border:1px solid #d8eadd;border-radius:18px;padding:22px;margin:12px 0}
    .wb-result-title{font-size:19px;font-weight:750;color:#245b3b}
    .wb-tag{display:inline-block;background:#e0f1e4;color:#245b3b;padding:7px 12px;border-radius:8px;margin:4px;font-size:12px;font-weight:650}
    </style>
    """, unsafe_allow_html=True)


def _headers():
    token = st.session_state.get("auth_token")
    if not token:
        return None
    return {"Authorization": f"Bearer {token}"}


def _request(method, url, *, payload=None, timeout=60):
    headers = _headers()
    if not headers:
        raise RuntimeError("Your login session was not found. Please sign in again.")
    response = requests.request(
        method, url, json=payload, headers=headers, timeout=timeout
    )
    if not response.ok:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise RuntimeError(f"Request failed ({response.status_code}): {detail}")
    return response.json() if response.content else {}


def get_stacks():
    response = requests.get(STACKS_URL, timeout=20)
    response.raise_for_status()
    data = response.json().get("stacks")
    if not isinstance(data, dict):
        raise ValueError("Invalid technology catalogue.")
    for key in ("frontend", "backend", "database"):
        if not isinstance(data.get(key), dict):
            raise ValueError(f"Missing {key} options.")
    return data


def stack_options(category):
    return {
        name: item["id"]
        for name, item in category.items()
        if isinstance(item, dict) and "id" in item
    }


def _format_api_error(response):
    """Extract FastAPI validation details instead of showing only '422 Client Error'."""
    try:
        body = response.json()
    except ValueError:
        body = {}

    detail = body.get("detail") if isinstance(body, dict) else None
    if isinstance(detail, list):
        lines = []
        for item in detail:
            if not isinstance(item, dict):
                lines.append(str(item))
                continue
            location = item.get("loc") or []
            field = ".".join(str(part) for part in location if part != "body") or "request"
            message = item.get("msg") or item.get("type") or "Invalid value"
            lines.append(f"• {field}: {message}")
        detail_text = "\n".join(lines) or "The backend rejected the request payload."
    elif detail:
        detail_text = str(detail)
    else:
        detail_text = (getattr(response, "text", "") or "").strip() or "No error details were returned."

    status = getattr(response, "status_code", "unknown")
    if status == 422:
        return RuntimeError(
            "The AI planning API rejected one or more fields (HTTP 422).\n"
            f"{detail_text}\n\n"
            "Check the field named above. If it mentions an unknown/extra field, "
            "the API container is probably running an older Website Builder schema."
        )
    return RuntimeError(f"Website Builder API error (HTTP {status}): {detail_text}")


def create_ai_plan(payload):
    """Create a blueprint and preserve actionable FastAPI error details."""
    normalized = dict(payload or {})
    normalized["description"] = str(normalized.get("description") or "").strip()

    # The backend requires one default locale. Be defensive against a cleared
    # Streamlit multiselect or stale session state.
    languages = normalized.get("site_languages") or ["English"]
    if isinstance(languages, str):
        languages = [languages]
    normalized["site_languages"] = list(dict.fromkeys(languages)) or ["English"]

    # An ordinary domain pasted without a scheme is a common user input.
    reference_url = normalized.get("reference_url")
    if isinstance(reference_url, str):
        reference_url = reference_url.strip()
        if reference_url and not reference_url.startswith(("http://", "https://")):
            reference_url = "https://" + reference_url
        normalized["reference_url"] = reference_url or None

    response = requests.post(AI_PLAN_URL, json=normalized, timeout=240)
    if not response.ok:
        raise _format_api_error(response)
    try:
        return response.json()
    except ValueError as exc:
        raise RuntimeError("The AI planning API returned an invalid JSON response.") from exc


def generate_project(blueprint, instructions="", output_format=None):
    payload = {
        "blueprint": blueprint,
        "additional_instructions": instructions.strip()
    }
    if output_format:
        payload["output_format"] = output_format
    return _request("POST", GENERATE_URL, payload=payload, timeout=600)


def load_projects():
    return _request("GET", PROJECTS_URL, timeout=30)


def load_project_detail(project_id):
    """Fetch an already-saved project; this does not call the code generator."""
    return _request("GET", f"{PROJECTS_URL}/{project_id}", timeout=60)


def get_project_preview_url(project_id):
    """Fetch a short-lived, owner-authorized URL on the isolated preview origin."""
    cache_key = f"website_builder_preview_{project_id}"
    cached = st.session_state.get(cache_key)
    if cached and cached.get("expires_at", 0) > time.time() + 30:
        return cached["url"]

    response = _request(
        "GET",
        PROJECT_PREVIEW_URL.format(project_id=project_id),
        timeout=30,
    )
    preview_url = response.get("preview_url")
    if not preview_url:
        raise RuntimeError("The backend did not return a preview URL.")

    st.session_state[cache_key] = {
        "url": preview_url,
        "expires_at": time.time() + int(response.get("expires_in", 600)) - 45,
    }
    return preview_url


def _render_live_preview(project_id, *, height=720):
    """Render v0 preview through the isolated preview-only proxy origin."""
    try:
        preview_url = get_project_preview_url(project_id)
        st.components.v1.iframe(
            preview_url,
            height=height,
            scrolling=True,
        )
        st.caption(
            "Live preview runs in v0's isolated sandbox on a separate origin. "
            "Preview access is temporary and refreshes when this workspace reruns."
        )
        return True
    except Exception as exc:
        st.warning(f"Live preview is not available: {exc}")
        return False



def start_docker_preview(project_id):
    """Start or reuse the local Docker preview for a saved project."""
    return _request(
        "POST",
        DOCKER_PREVIEW_URL.format(project_id=project_id),
        timeout=120,
    )


def _render_docker_preview(project_id, *, height=650):
    """Render a static project served by its isolated Docker container."""
    try:
        with st.spinner("Starting isolated Docker preview..."):
            result = start_docker_preview(project_id)
        preview_url = result.get("preview_url")
        if not preview_url:
            raise RuntimeError("The preview service did not return a URL.")
        st.components.v1.iframe(preview_url, height=height, scrolling=True)
        st.caption(
            "Preview is served from a separate Docker container with read-only project files "
            "and CPU/memory limits. It is local to this computer."
        )
        if st.button("⏹ Stop preview", key=f"wb_stop_docker_preview_{project_id}"):
            _request(
                "POST",
                f"{DOCKER_PREVIEW_URL.format(project_id=project_id)}/stop",
                timeout=30,
            )
            st.success("Preview container stopped.")
            st.rerun()
        return True
    except Exception as exc:
        st.warning(f"Docker preview is not available: {exc}")
        return False


def _source_file_map(raw_files):
    """Normalize supported backend source-file response shapes to {path: code}."""
    if isinstance(raw_files, dict):
        result = {}
        for path, value in raw_files.items():
            if isinstance(value, str):
                result[str(path)] = value
            elif isinstance(value, dict):
                code = value.get("content", value.get("code", value.get("text")))
                if code is not None:
                    result[str(value.get("path") or value.get("filename") or path)] = str(code)
        return result

    result = {}
    if isinstance(raw_files, list):
        for item in raw_files:
            if isinstance(item, str):
                # A path-only entry is metadata, not file contents.
                continue
            if isinstance(item, dict):
                path = item.get("path") or item.get("filename") or item.get("name")
                code = item.get("content", item.get("code", item.get("text")))
                if path and code is not None:
                    result[str(path)] = str(code)
    return result


def _code_language(filename):
    extension = str(filename).rsplit(".", 1)[-1].lower() if "." in str(filename) else "text"
    return {
        "py": "python", "js": "javascript", "jsx": "jsx", "ts": "typescript",
        "tsx": "tsx", "html": "html", "css": "css", "json": "json",
        "yml": "yaml", "yaml": "yaml", "md": "markdown", "sh": "bash",
        "sql": "sql", "toml": "toml", "xml": "xml"
    }.get(extension, "text")



def save_project_file(project_id, filename, content):
    return _request(
        "PUT",
        PROJECT_FILE_URL.format(project_id=project_id),
        payload={"filename": filename, "content": content},
        timeout=60,
    )


def restore_file_version(project_id, filename, version_id):
    return _request("POST", f"{PROJECTS_URL}/{project_id}/files/restore", payload={
        "filename": filename, "version_id": version_id,
    }, timeout=60)


def request_ai_file_edit(project_id, filename, instruction):
    return _request(
        "POST",
        PROJECT_EDIT_URL.format(project_id=project_id),
        payload={"filename": filename, "instruction": instruction},
        timeout=300,
    )


def _visual_editor_css(settings):
    selector = settings.get("target", "body")
    # Only allow known, non-arbitrary selectors in the visual control surface.
    allowed = {"body", "header", "nav", "main", "footer", ".hero", ".container", ".card", ".btn", "button"}
    if selector not in allowed:
        selector = "body"
    return (
        f"{selector} {{\n"
        f"  color: {settings['text']} !important;\n"
        f"  background-color: {settings['background']} !important;\n"
        f"  font-family: {settings['font']} !important;\n"
        f"  border-radius: {settings['radius']}px;\n"
        f"  --tribal-ai-accent: {settings['accent']};\n"
        f"  --tribal-ai-section-spacing: {settings['spacing']}px;\n"
        f"}}\n"
        f"{selector} a, {selector} button, {selector} .btn {{ color: {settings['accent']} !important; }}"
    )


def _render_advanced_visual_editor(project_id, filename, original, state_key):
    """Token-free visual styling controls with an in-memory draft and undo/redo."""
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in {"html", "htm"}:
        return original

    st.markdown("### 🎨 Advanced Visual Editor")
    st.caption("Adjust common design properties without an AI request. Changes remain a draft until you save.")
    settings_key = f"{state_key}_visual_settings_{filename}"
    defaults = {
        "target": "body", "accent": "#28633f", "background": "#ffffff",
        "text": "#173e29", "font": "Inter, Arial, sans-serif", "radius": 14, "spacing": 24,
    }
    settings = dict(defaults)
    settings.update(st.session_state.get(settings_key, {}))
    settings["target"] = st.selectbox(
        "Apply styles to", ["body", "header", "nav", "main", "footer", ".hero", ".container", ".card", ".btn", "button"],
        index=["body", "header", "nav", "main", "footer", ".hero", ".container", ".card", ".btn", "button"].index(settings["target"]),
        key=f"{state_key}_visual_target_{filename}",
    )
    c1, c2, c3 = st.columns(3)
    with c1:
        settings["accent"] = st.color_picker("Accent", settings["accent"], key=f"{state_key}_visual_accent_{filename}")
        settings["background"] = st.color_picker("Background", settings["background"], key=f"{state_key}_visual_bg_{filename}")
    with c2:
        settings["text"] = st.color_picker("Text", settings["text"], key=f"{state_key}_visual_text_{filename}")
        settings["font"] = st.selectbox("Font", ["Inter, Arial, sans-serif", "Arial, sans-serif", "Georgia, serif", "'Trebuchet MS', sans-serif", "system-ui, sans-serif"], index=["Inter, Arial, sans-serif", "Arial, sans-serif", "Georgia, serif", "'Trebuchet MS', sans-serif", "system-ui, sans-serif"].index(settings["font"]), key=f"{state_key}_visual_font_{filename}")
    with c3:
        settings["radius"] = st.slider("Corner radius", 0, 32, int(settings["radius"]), key=f"{state_key}_visual_radius_{filename}")
        settings["spacing"] = st.slider("Section spacing", 8, 64, int(settings["spacing"]), key=f"{state_key}_visual_spacing_{filename}")

    settings["target"] = settings["target"]
    st.session_state[settings_key] = settings
    css = _visual_editor_css(settings)
    start = "/* TRIBAL_AI_VISUAL_EDITOR_START */"
    end = "/* TRIBAL_AI_VISUAL_EDITOR_END */"
    style_block = f"{start}\n{css}\n{end}"
    draft_key = f"{state_key}_visual_draft_{filename}"
    undo_key = f"{state_key}_visual_undo_{filename}"
    redo_key = f"{state_key}_visual_redo_{filename}"
    base_key = f"{state_key}_visual_base_{filename}"
    if st.session_state.get(base_key) != original:
        st.session_state[base_key] = original
        st.session_state[draft_key] = original
        st.session_state[undo_key] = []
        st.session_state[redo_key] = []

    if st.button("Apply visual settings to draft", key=f"{state_key}_visual_apply_{filename}"):
        current = st.session_state.get(draft_key, original)
        previous = current
        if start in current and end in current:
            before = current.split(start, 1)[0]
            after = current.split(end, 1)[1]
            current = before + style_block + after
        elif extension in {"html", "htm"}:
            if "</head>" in current.lower():
                index = current.lower().rfind("</head>")
                current = current[:index] + f"<style>\n{style_block}\n</style>\n" + current[index:]
            else:
                current = f"<style>\n{style_block}\n</style>\n" + current
        else:
            current = current.rstrip() + "\n\n" + style_block + "\n"
        if current != previous:
            st.session_state[undo_key] = (st.session_state.get(undo_key, []) + [previous])[-30:]
            st.session_state[redo_key] = []
            st.session_state[draft_key] = current
            revision_key = f"{state_key}_revision_{filename}"
            st.session_state[revision_key] = st.session_state.get(revision_key, 0) + 1
        st.rerun()

    undo_col, redo_col, reset_col = st.columns(3)
    with undo_col:
        if st.button("↶ Undo", disabled=not st.session_state.get(undo_key), key=f"{state_key}_visual_undo_btn_{filename}"):
            current = st.session_state.get(draft_key, original)
            stack = st.session_state.get(undo_key, [])
            if stack:
                st.session_state[redo_key] = (st.session_state.get(redo_key, []) + [current])[-30:]
                st.session_state[draft_key] = stack.pop()
                st.session_state[undo_key] = stack
                revision_key = f"{state_key}_revision_{filename}"
                st.session_state[revision_key] = st.session_state.get(revision_key, 0) + 1
                st.rerun()
    with redo_col:
        if st.button("↷ Redo", disabled=not st.session_state.get(redo_key), key=f"{state_key}_visual_redo_btn_{filename}"):
            current = st.session_state.get(draft_key, original)
            stack = st.session_state.get(redo_key, [])
            if stack:
                st.session_state[undo_key] = (st.session_state.get(undo_key, []) + [current])[-30:]
                st.session_state[draft_key] = stack.pop()
                st.session_state[redo_key] = stack
                revision_key = f"{state_key}_revision_{filename}"
                st.session_state[revision_key] = st.session_state.get(revision_key, 0) + 1
                st.rerun()
    with reset_col:
        if st.button("Reset visual draft", key=f"{state_key}_visual_reset_{filename}"):
            st.session_state[draft_key] = original
            st.session_state[undo_key] = []
            st.session_state[redo_key] = []
            revision_key = f"{state_key}_revision_{filename}"
            st.session_state[revision_key] = st.session_state.get(revision_key, 0) + 1
            st.rerun()

    draft = st.session_state.get(draft_key, original)
    if draft != original:
        st.success("Visual changes are in the unsaved draft. Save changes below to create a recoverable version.")
    if extension in {"html", "htm"}:
        with st.expander("Preview visual draft", expanded=True):
            st.components.v1.html(draft, height=440, scrolling=True)
    return draft


def _show_code_workspace(project_id, project_name, files, state_key):
    """Edit project files and choose the preview mechanism for the generated stack."""
    if not files:
        st.info("No source files are available in this project.")
        return

    st.divider()
    st.markdown("## 🧑‍💻 Website Studio Workspace")
    st.caption(f"Editing {project_name}. Changes are saved to your existing project.")

    filenames = sorted(files.keys())
    preferred_files = (
        "index.html", "app/page.tsx", "src/app/page.tsx",
        "pages/index.tsx", "src/pages/index.tsx", "src/App.tsx",
        "src/main.tsx", "src/main.jsx", "index.jsx", "index.js",
    )
    preferred = next((name for name in preferred_files if name in files), filenames[0])
    selected = st.selectbox(
        "Select project file", filenames, index=filenames.index(preferred),
        key=f"{state_key}_selected_file_v2",
    )

    revision_key = f"{state_key}_revision_{selected}"
    revision = st.session_state.get(revision_key, 0)
    editor_key = f"{state_key}_editor_{selected}_{revision}"

    visual_draft = _render_advanced_visual_editor(project_id, selected, files[selected], state_key)

    left, right = st.columns([1, 1], gap="large")
    with left:
        st.markdown(f"### </> {selected}")
        edited_content = st.text_area(
            "Source code", value=visual_draft, height=570,
            key=editor_key, label_visibility="collapsed",
        )
        has_unsaved_changes = edited_content != files[selected]
        if has_unsaved_changes:
            st.warning("You have unsaved changes. Save them to update the project, or discard the draft.")
        else:
            st.caption("All changes are saved.")

        save_col, reset_col = st.columns(2)
        with save_col:
            save_clicked = st.button(
                "💾 Save changes", type="primary", use_container_width=True,
                disabled=not has_unsaved_changes,
                key=f"{state_key}_save_{selected}",
            )
        with reset_col:
            reset_clicked = st.button(
                "↶ Discard draft", use_container_width=True,
                disabled=not has_unsaved_changes,
                key=f"{state_key}_discard_{selected}",
            )
        if reset_clicked:
            st.session_state[revision_key] = revision + 1
            st.session_state[f"{state_key}_visual_base_{selected}"] = files[selected]
            st.session_state[f"{state_key}_visual_draft_{selected}"] = files[selected]
            st.session_state[f"{state_key}_visual_undo_{selected}"] = []
            st.session_state[f"{state_key}_visual_redo_{selected}"] = []
            st.rerun()
        if save_clicked:
            try:
                save_project_file(project_id, selected, edited_content)
                files[selected] = edited_content
                st.session_state[f"{state_key}_visual_base_{selected}"] = edited_content
                st.session_state[f"{state_key}_visual_draft_{selected}"] = edited_content
                st.session_state[f"{state_key}_visual_undo_{selected}"] = []
                st.session_state[f"{state_key}_visual_redo_{selected}"] = []
                st.session_state.pop(f"{state_key}_versions_{selected}", None)
                st.success("Source file saved successfully. A previous version is available in Version History.")
            except Exception as exc:
                _show_error(exc)

        st.download_button(
            "⬇️ Download selected file", data=edited_content,
            file_name=selected.split("/")[-1],
            key=f"{state_key}_download_{selected}", use_container_width=True,
        )

    project_detail = st.session_state.get(f"{state_key}_project_metadata", {})
    provider = (
        project_detail.get("provider")
        or st.session_state.get("website_builder_open_project", {}).get("provider")
        or st.session_state.get("website_builder_last_provider")
        or os.getenv("WEBSITE_GENERATOR_PROVIDER", "")
    ).lower()

    with right:
        st.markdown("### 🌐 Live Website Preview")
        if provider == "v0":
            # Next.js/React projects generated by v0 use the v0-hosted sandbox.
            _render_live_preview(project_id, height=650)
        elif "index.html" in files and (
            provider in {"groq_standalone", "standalone_html", "groq"}
            or len(files) == 1
        ):
            # A standalone index.html is already self-contained. Render it in
            # Streamlit's isolated HTML component instead of asking the API
            # container to launch Docker (the API image does not include Docker).
            html_content = visual_draft if selected == "index.html" else files.get("index.html", "")
            if isinstance(html_content, str) and html_content.strip():
                st.components.v1.html(
                    html_content,
                    height=650,
                    scrolling=True,
                )
                st.caption(
                    "Standalone website preview. This runs in an isolated browser "
                    "component and does not require the Docker daemon."
                )
            else:
                st.warning("The saved index.html file is empty, so it cannot be previewed.")
        elif "index.html" in files:
            # Do not ask the API container to launch Docker. Multi-file projects
            # should use the v0 preview origin or be run from the downloaded ZIP.
            st.info(
                "This project uses separate source files or a build step. "
                "Download the ZIP and run the commands in its README to preview it locally."
            )
        else:
            st.info(
                "This is a framework project without a standalone index.html preview. "
                "Download the complete project ZIP and follow its README setup instructions."
            )

    _render_functional_audit(
        project_id,
        project_detail.get("functional_audit"),
        state_key,
    )

    with st.expander("🕘 Version History & Rollback", expanded=False):
        st.caption("Each successful save preserves the previous file. Up to 20 versions are retained per file.")
        if st.button("Refresh version history", key=f"{state_key}_refresh_versions_{selected}"):
            st.session_state.pop(f"{state_key}_versions_{selected}", None)
        versions_key = f"{state_key}_versions_{selected}"
        if versions_key not in st.session_state:
            try:
                version_data = requests.get(
                    f"{PROJECTS_URL}/{project_id}/files/versions",
                    params={"filename": selected}, headers=_headers(), timeout=30,
                )
                if version_data.ok:
                    st.session_state[versions_key] = version_data.json().get("versions", [])
                else:
                    st.session_state[versions_key] = []
                    st.caption("No saved versions yet, or version history is not available on the running backend.")
            except Exception as exc:
                st.caption(f"Version history unavailable: {exc}")
                st.session_state[versions_key] = []
        versions = st.session_state.get(versions_key, [])
        if versions:
            labels = {f"{item.get('created_at', 'Unknown date')} · {item.get('reason', 'save')} · {item.get('size', 0)} chars": item.get("version_id") for item in versions}
            chosen_label = st.selectbox("Choose a previous version", list(labels), key=f"{state_key}_version_choice_{selected}")
            if st.button("Restore selected version", key=f"{state_key}_restore_version_{selected}"):
                try:
                    with st.spinner("Validating and restoring the selected version..."):
                        restored = restore_file_version(project_id, selected, labels[chosen_label])
                    files[selected] = restored.get("content", files[selected])
                    st.session_state.pop(versions_key, None)
                    st.session_state[f"{state_key}_revision_{selected}"] = st.session_state.get(f"{state_key}_revision_{selected}", 0) + 1
                    st.success("Previous version restored. The version it replaced is also retained in history.")
                    st.rerun()
                except Exception as exc:
                    _show_error(exc)

    if provider != "v0":
        st.divider()
        st.markdown("### ✨ Edit an existing page with AI")
        target_scope = st.text_input(
            "Page or component to update",
            placeholder="Example: Home page hero, Products page, Contact form, navigation",
            key=f"{state_key}_target_scope_{selected}",
            help="Name the exact page or component. For a single index.html project, the AI edits that file while being instructed to preserve unrelated sections.",
        )
        instruction = st.text_area(
            "Describe the change",
            placeholder="Example: On the Products page, add category filters and improve product cards. Do not change other pages.",
            height=110, key=f"{state_key}_instruction_{selected}",
        )
        if st.button(
            "🤖 Apply AI changes", type="primary", use_container_width=True,
            key=f"{state_key}_ai_apply_{selected}",
        ):
            if len(instruction.strip()) < 3:
                st.warning("Please describe the change you want.")
            else:
                try:
                    scoped_instruction = instruction.strip()
                    if target_scope.strip():
                        scoped_instruction = (
                            f"TARGET PAGE/COMPONENT: {target_scope.strip()}\n"
                            "STRICT SCOPE: Change only the named page/component and the minimum shared styles or scripts required. "
                            "Preserve all unrelated pages, routes, content, existing functionality, integrations and project structure. "
                            "Do not remove features or replace the whole website with a simplified version.\n\n"
                            f"USER CHANGE REQUEST: {scoped_instruction}"
                        )
                    with st.spinner("AI is updating the selected page/component and preserving other project files..."):
                        result = request_ai_file_edit(project_id, selected, scoped_instruction)
                    revised = result.get("content")
                    if not isinstance(revised, str) or not revised.strip():
                        raise RuntimeError("Qwen3 returned no revised source code.")
                    files[selected] = revised
                    st.session_state[revision_key] = revision + 1
                    st.success("AI changes were saved. Refreshing the editor...")
                    st.rerun()
                except Exception as exc:
                    _show_error(exc)
    else:
        st.caption(
            "This project was generated by v0. The current in-app Qwen3 file editor "
            "is not used for this project."
        )




def _render_functional_audit(project_id, audit, state_key):
    """Show the backend's diagnostic-only static audit and allow an owner to rerun it."""
    st.divider()
    st.markdown("### 🧪 Website quality and functionality check")
    st.caption(
        "This check inspects saved source code for common issues. It does not run the website "
        "or prove that APIs, authentication, payments, forms or database operations work."
    )

    if isinstance(audit, dict):
        summary = audit.get("summary") or {}
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Files scanned", summary.get("files_scanned", 0))
        c2.metric("Errors", summary.get("errors", 0))
        c3.metric("Warnings", summary.get("warnings", 0))
        c4.metric("Info", summary.get("information", 0))
        status = audit.get("status", "unknown")
        if status == "no_static_issues_found":
            st.success("No issues were detected by the static source checks.")
        elif status == "needs_attention":
            st.warning("The source check found items that should be reviewed before deployment.")
        else:
            st.info(f"Audit status: {status}")

        issues = audit.get("issues") or []
        if issues:
            for issue in issues:
                severity = str(issue.get("severity", "info")).lower()
                message = f"**{issue.get('code', 'finding')}** · `{issue.get('file', '(project)')}`\n\n{issue.get('message', '')}"
                if severity == "error":
                    st.error(message)
                elif severity == "warning":
                    st.warning(message)
                else:
                    st.info(message)
        else:
            st.caption("No static findings were returned.")

        limitations = audit.get("limitations") or []
        if limitations:
            with st.expander("What this check cannot verify"):
                for limitation in limitations:
                    st.write(f"- {limitation}")
    else:
        st.info("No saved functional-audit result is available for this project yet.")

    if project_id and st.button(
        "↻ Run quality check again", key=f"{state_key}_rerun_functional_audit",
        use_container_width=True,
    ):
        try:
            with st.spinner("Checking the latest saved project files..."):
                result = _request("POST", FUNCTIONAL_AUDIT_URL.format(project_id=project_id), timeout=60)
            refreshed = result.get("functional_audit")
            if not isinstance(refreshed, dict):
                raise RuntimeError("The backend did not return functional-audit details.")
            metadata_key = f"{state_key}_project_metadata"
            metadata = st.session_state.get(metadata_key, {})
            metadata["functional_audit"] = refreshed
            st.session_state[metadata_key] = metadata
            last_generated = st.session_state.get("website_builder_last_generated")
            if isinstance(last_generated, dict):
                project = last_generated.get("project") or last_generated
                if str(project.get("project_id") or project.get("id") or "") == str(project_id):
                    project["functional_audit"] = refreshed
                    if "project" in last_generated:
                        last_generated["project"] = project
                    st.session_state["website_builder_last_generated"] = last_generated
            st.success("Quality check refreshed using the latest saved files.")
            st.rerun()
        except Exception as exc:
            _show_error(exc)

def _show_error(exc):
    message = str(exc)
    if "401" in message or "403" in message:
        st.error("Your session may have expired or you may not have access. Please sign in again.")
    else:
        st.error(message)


def _show_project_library():
    st.markdown(
        '<div class="wb-heading">Your Generated Projects</div>'
        '<div class="wb-sub">Open a saved project to browse its existing source files. '
        'Opening a project does not regenerate it.</div>',
        unsafe_allow_html=True
    )
    if st.button("↻ Refresh projects", key="wb_refresh_projects"):
        st.session_state.pop("website_builder_projects", None)
        st.session_state.pop("website_builder_open_project", None)

    if "website_builder_projects" not in st.session_state:
        try:
            data = load_projects()
            st.session_state["website_builder_projects"] = data.get("projects", [])
        except Exception as exc:
            _show_error(exc)
            return

    projects = st.session_state.get("website_builder_projects", [])
    if not projects:
        st.info("You have not generated any projects yet.")
        return

    for project in projects:
        project_id = project.get("project_id") or project.get("id")
        name = project.get("project_name", "Untitled project")
        with st.expander(f"📁 {name}"):
            st.caption(f"Project ID: {project_id or 'Unavailable'}")
            st.write(project.get("summary", project.get("description", "")))
            if project_id:
                action_cols = st.columns([1, 1, 1])
                with action_cols[0]:
                    if st.button("✏️ Rename", key=f"wb_rename_toggle_{project_id}", use_container_width=True):
                        st.session_state[f"wb_rename_open_{project_id}"] = not st.session_state.get(f"wb_rename_open_{project_id}", False)
                with action_cols[1]:
                    if st.button("📑 Duplicate", key=f"wb_duplicate_{project_id}", use_container_width=True):
                        try:
                            with st.spinner("Duplicating project and its saved versions..."):
                                _request("POST", f"{PROJECTS_URL}/{project_id}/duplicate", timeout=60)
                            st.session_state.pop("website_builder_projects", None)
                            st.success("Project duplicated. The copy is available in My Projects.")
                            st.rerun()
                        except Exception as exc:
                            _show_error(exc)
                with action_cols[2]:
                    if st.button("🗑️ Delete", key=f"wb_delete_toggle_{project_id}", use_container_width=True):
                        st.session_state[f"wb_delete_open_{project_id}"] = not st.session_state.get(f"wb_delete_open_{project_id}", False)
                if st.session_state.get(f"wb_rename_open_{project_id}"):
                    rename_value = st.text_input("New project name", value=name, key=f"wb_rename_value_{project_id}", max_chars=120)
                    if st.button("Save project name", key=f"wb_rename_save_{project_id}", type="primary"):
                        try:
                            _request("PATCH", f"{PROJECTS_URL}/{project_id}", payload={"project_name": rename_value.strip()}, timeout=30)
                            st.session_state.pop("website_builder_projects", None)
                            st.session_state[f"wb_rename_open_{project_id}"] = False
                            st.success("Project renamed successfully.")
                            st.rerun()
                        except Exception as exc:
                            _show_error(exc)
                if st.session_state.get(f"wb_delete_open_{project_id}"):
                    st.warning("This permanently deletes the saved project files and project record. This cannot be undone.")
                    confirmed = st.checkbox("I understand. Permanently delete this project.", key=f"wb_delete_confirm_{project_id}")
                    if st.button("Confirm permanent deletion", key=f"wb_delete_confirm_button_{project_id}", type="primary", disabled=not confirmed):
                        try:
                            _request("DELETE", f"{PROJECTS_URL}/{project_id}?confirm=true", timeout=60)
                            st.session_state.pop("website_builder_projects", None)
                            opened = st.session_state.get("website_builder_open_project") or {}
                            if str(opened.get("project_id")) == str(project_id):
                                st.session_state.pop("website_builder_open_project", None)
                            st.session_state.pop(f"wb_delete_open_{project_id}", None)
                            st.success("Project permanently deleted.")
                            st.rerun()
                        except Exception as exc:
                            _show_error(exc)
            if project.get("builder_mode"):
                mode_label = {"quick": "Quick Website", "business": "Business Website", "fullstack": "Full-Stack Application"}.get(project.get("builder_mode"), project.get("builder_mode"))
                st.caption(f"Project type: {mode_label}")
            if project.get("frontend") or project.get("backend"):
                st.caption(
                    f"Stack: {project.get('frontend', '—')} · "
                    f"{project.get('backend', '—')} · {project.get('database', '—')}"
                )
            if not project_id:
                st.warning("This project record has no project ID, so its files cannot be opened.")
                continue
            if st.button("📂 Open existing source code", key=f"wb_open_{project_id}", use_container_width=True):
                try:
                    with st.spinner("Loading saved project files..."):
                        detail = load_project_detail(project_id)
                    project_detail = detail.get("project", detail)
                    raw_files = project_detail.get("source_files") or project_detail.get("files") or {}
                    files = _source_file_map(raw_files)
                    st.session_state["website_builder_open_project"] = {
                        "project_id": project_id,
                        "project_name": project_detail.get("project_name", name),
                        "provider": project_detail.get("provider", ""),
                        "output_format": project_detail.get("output_format", ""),
                        "files": files,
                    }
                    st.session_state[
                        f"wb_library_{project_id}_project_metadata"
                    ] = project_detail
                    if not files:
                        st.warning("The project was found, but the API returned file paths without source contents. Check the backend project storage reader.")
                except Exception as exc:
                    _show_error(exc)

    opened = st.session_state.get("website_builder_open_project")
    if opened:
        st.divider()
        st.subheader(f"🧑‍💻 Source code: {opened.get('project_name', 'Project')}")
        files = opened.get("files", {})
        if files:
            file_names = sorted(files)
            selected_file = st.selectbox(
                "Select a file to view",
                file_names,
                key=f"wb_source_select_{opened['project_id']}"
            )
            source = files[selected_file]
            st.caption(f"{len(files)} source files loaded · {selected_file}")
            st.markdown(f"#### </> `{selected_file}`")
            st.code(
                source,
                language=_code_language(selected_file),
                line_numbers=True,
                wrap_lines=False,
            )

            if set(files.keys()) == {"index.html"}:
                st.download_button(
                    "⬇️ Download complete website (index.html)",
                    data=files["index.html"],
                    file_name="index.html",
                    mime="text/html",
                    key=f"wb_source_download_{opened['project_id']}_single_html",
                    use_container_width=True,
                )
            else:
                st.download_button(
                    "⬇️ Download selected file",
                    data=source,
                    file_name=selected_file.split("/")[-1],
                    key=f"wb_source_download_{opened['project_id']}_{selected_file}"
                )

                archive = io.BytesIO()
                with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zip_file:
                    for path, content in files.items():
                        zip_file.writestr(path, content)
                st.download_button(
                    "📦 Download complete project (ZIP)",
                    data=archive.getvalue(),
                    file_name=f"{opened.get('project_name', 'project').replace(' ', '_')}_source.zip",
                    mime="application/zip",
                    key=f"wb_source_zip_{opened['project_id']}"
                )
        else:
            st.info("No source contents are available to display for this project yet.")

        if files:
            st.session_state[
                f"wb_library_{opened['project_id']}_project_metadata"
            ] = opened
            _show_code_workspace(
                opened["project_id"],
                opened.get("project_name", "Project"),
                files,
                f"wb_library_{opened['project_id']}",
            )


INDIA_FEATURE_OPTIONS = {
    "upi_payments": "UPI / payment gateway integration",
    "gst_invoices": "GST-ready invoices (owner-configured tax rules)",
    "whatsapp_updates": "WhatsApp enquiries and order updates",
    "cash_on_delivery": "Cash on delivery (COD)",
    "shipping_workflows": "Shipping and order tracking",
    "inventory_management": "Inventory and stock management",
    "customer_management": "Customer profiles and order history",
    "staff_roles": "Staff accounts and permissions",
    "sales_reports": "Sales and business reports",
}

SUPPORTED_SITE_LANGUAGES = [
    "English", "Hindi", "Bengali", "Tamil", "Telugu", "Marathi", "Gujarati",
    "Kannada", "Malayalam", "Punjabi", "Odia", "Urdu", "Assamese", "Nepali",
    "Sanskrit", "Kashmiri", "Konkani", "Manipuri", "Bodo", "Santali",
]


def _current_builder_preferences(builder_mode):
    selected_features = [
        key for key in INDIA_FEATURE_OPTIONS
        if st.session_state.get(f"wb_india_feature_{key}", False)
    ] if builder_mode in {"business", "fullstack"} else []
    return {
        "business_category": st.session_state.get("wb_business_category", "general"),
        "india_business_features": selected_features,
        "site_languages": st.session_state.get("wb_site_languages") or ["English"],
        "pwa_enabled": bool(st.session_state.get("wb_pwa_enabled", False) and builder_mode in {"business", "fullstack"}),
        "reference_url": (st.session_state.get("wb_reference_url", "").strip() or None),
        "design_notes": st.session_state.get("wb_design_notes", "").strip(),
    }


def _plan_signature(builder_mode):
    prefs = _current_builder_preferences(builder_mode)
    return json.dumps(prefs, sort_keys=True, ensure_ascii=False)


def _workspace_header():
    st.markdown("""
    <div class="wb-hero">
      <div class="wb-badge">TRIBAL AI • AI WEBSITE & BUSINESS STUDIO</div>
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:18px">
        <div>
          <div class="wb-title">Build your business online with AI</div>
          <div class="wb-description">Create a website, add Indian business workflows, support regional languages and prepare an installable mobile experience — from one guided workspace.</div>
        </div>
        <div class="wb-icon">🛠️</div>
      </div>
    </div>
    """, unsafe_allow_html=True)


def _navigate_workspace(section, mode=None):
    """Update navigation before Streamlit instantiates the next run's widgets."""
    st.session_state["wb_workspace_section"] = section
    if mode:
        st.session_state["website_builder_builder_mode_v2"] = mode


def _show_workspace_overview():
    st.markdown("## Your Website Builder workspace")
    st.caption("A guided space to plan, generate, configure and manage your websites and applications.")
    projects = st.session_state.get("website_builder_projects")
    if projects is None:
        try:
            projects = load_projects().get("projects", [])
            st.session_state["website_builder_projects"] = projects
        except Exception as exc:
            projects = []
            _show_error(exc)
    total = len(projects or [])
    live = sum(1 for p in (projects or []) if str(p.get("status", "")).lower() in {"published", "live", "deployed"})
    multi = sum(1 for p in (projects or []) if p.get("builder_mode") in {"business", "fullstack"})
    c1, c2, c3 = st.columns(3)
    c1.metric("Saved projects", total)
    c2.metric("Business / full-stack", multi)
    c3.metric("Published projects", live)

    st.markdown("### Start something new")
    a, b, c = st.columns(3)
    with a:
        st.markdown('<div class="wb-card"><div class="wb-card-icon">⚡</div><div class="wb-card-title">Quick Website</div><div class="wb-card-sub">Landing pages, portfolios and simple websites.</div></div>', unsafe_allow_html=True)
        st.button(
            "Create quick website", key="wb_overview_quick", use_container_width=True,
            on_click=_navigate_workspace, args=("Create & Plan", "Quick Website"),
        )
    with b:
        st.markdown('<div class="wb-card"><div class="wb-card-icon">🇮🇳</div><div class="wb-card-title">Business Website</div><div class="wb-card-sub">Storefront, payments, GST, orders and admin tools.</div></div>', unsafe_allow_html=True)
        st.button(
            "Build a business", key="wb_overview_business", use_container_width=True,
            on_click=_navigate_workspace, args=("Create & Plan", "Business Website"),
        )
    with c:
        st.markdown('<div class="wb-card"><div class="wb-card-icon">🧩</div><div class="wb-card-title">Full-Stack Application</div><div class="wb-card-sub">Custom frontend, backend, database and APIs.</div></div>', unsafe_allow_html=True)
        st.button(
            "Build an application", key="wb_overview_fullstack", use_container_width=True,
            on_click=_navigate_workspace, args=("Create & Plan", "Full-Stack Application"),
        )

    st.markdown("### Your recent projects")
    if projects:
        for project in projects[:5]:
            name = project.get("project_name", "Untitled project")
            mode = project.get("builder_mode", "quick")
            status = project.get("status", "generated")
            st.markdown(f"**{name}**  ·  `{mode}`  ·  {status}")
        st.button(
            "Open all projects", key="wb_overview_all_projects",
            on_click=_navigate_workspace, args=("My Projects",),
        )
    else:
        st.info("Your generated projects will appear here after you create your first website.")


def _show_business_studio_settings():
    st.markdown("## India-first Business Studio")
    st.caption("Choose the business workflows you want Tribal AI to include in the generated project. These are project requirements, not live service connections.")
    categories = ["General business", "Grocery / food retail", "Clothing / fashion", "Electronics", "Beauty / wellness", "Education", "Healthcare", "Travel / hospitality", "Real estate", "Professional services", "Other"]
    category_labels = {
        "General business": "general", "Grocery / food retail": "grocery", "Clothing / fashion": "fashion",
        "Electronics": "electronics", "Beauty / wellness": "beauty", "Education": "education",
        "Healthcare": "healthcare", "Travel / hospitality": "hospitality", "Real estate": "real_estate",
        "Professional services": "professional_services", "Other": "other",
    }
    current = st.session_state.get("wb_business_category", "general")
    labels = list(category_labels)
    current_label = next((label for label, value in category_labels.items() if value == current), labels[0])
    selected_label = st.selectbox("Business category", labels, index=labels.index(current_label), key="wb_business_category_label")
    st.session_state["wb_business_category"] = category_labels[selected_label]
    st.markdown("### Select business capabilities")
    left, right = st.columns(2)
    keys = list(INDIA_FEATURE_OPTIONS.items())
    split = (len(keys) + 1) // 2
    for col, subset in ((left, keys[:split]), (right, keys[split:])):
        with col:
            for key, label in subset:
                st.checkbox(label, key=f"wb_india_feature_{key}")
    enabled = [label for key, label in INDIA_FEATURE_OPTIONS.items() if st.session_state.get(f"wb_india_feature_{key}", False)]
    st.caption(f"{len(enabled)} capabilities selected. Credentials and provider accounts will be configured separately in a later integration step.")
    if enabled:
        st.success("Selected: " + ", ".join(enabled))
    st.info("Payment gateways, WhatsApp, shipping providers and GST settings are generated as secure integration points. They are not connected until the business owner supplies credentials and completes provider onboarding.")


def _show_language_studio_settings():
    st.markdown("## Multilingual Website Studio")
    st.caption("Choose the languages that should be available on the generated website.")
    selected = st.multiselect(
        "Website languages", SUPPORTED_SITE_LANGUAGES,
        max_selections=8, key="wb_site_languages",
    )
    if not selected:
        st.warning("No language selected. English will be used automatically when you create the blueprint.")
    else:
        st.success("Selected languages: " + ", ".join(selected))
        st.caption(f"Default language: {selected[0]}")
    st.info("The generator will create locale files and a language selector. Translation quality should be reviewed by a fluent speaker before publishing, especially for legal, medical and financial content.")


def _show_design_studio_settings():
    st.markdown("## Design Studio & Reference")
    st.caption("Provide a public website URL as optional design context and explain what you like about it.")
    st.text_input(
        "Reference website URL (optional)",
        placeholder="https://example.com",
        key="wb_reference_url",
        help="This phase passes the URL as text to the generator; Tribal AI does not crawl the page or capture a screenshot.",
    )
    st.text_area(
        "What should the design take inspiration from?",
        placeholder="For example: clean product cards, a minimal navigation bar, warm colours and a compact mobile layout.",
        height=120, key="wb_design_notes",
    )
    st.info("Reference-based generation will create an original design. Screenshot upload, page crawling and pixel-level recreation are not included in this first implementation phase.")


def _show_mobile_app_studio_settings():
    st.markdown("## Mobile App Studio")
    st.caption("Prepare eligible business and full-stack websites to be installable on phones.")
    st.checkbox("Include Progressive Web App (PWA) support", key="wb_pwa_enabled", help="Adds a web manifest, service worker and offline fallback to supported multi-file projects.")
    st.markdown("**PWA includes**")
    st.markdown("- Installable web app manifest and app metadata\n- Service worker with conservative caching\n- Offline fallback page\n- Setup notes for icons and HTTPS")
    st.warning("PWA support is not the same as a native Android or iOS app. Native app generation is a later phase.")




def _show_create_project():
    st.markdown('<div class="wb-heading">Step 1 · Choose what you want to create</div>', unsafe_allow_html=True)
    mode_labels = ["Quick Website", "Business Website", "Full-Stack Application"]
    builder_mode_label = st.radio(
        "Project type", mode_labels, horizontal=True,
        label_visibility="collapsed", key="website_builder_builder_mode_v2",
    )
    builder_mode = {
        "Quick Website": "quick",
        "Business Website": "business",
        "Full-Stack Application": "fullstack",
    }[builder_mode_label]
    # Keep the creation flow clean: project-mode guidance is conveyed by the
    # selected controls and output options, not a repeated blue information banner.

    # Business Website defaults to one combined frontend file because this is
    # easiest for non-technical users to preview, edit and download. Users can
    # still opt into a complete multi-file app. Full-Stack always remains multi-file.
    if builder_mode == "business":
        st.markdown('<div class="wb-heading">Optional · Choose how your website is built</div>', unsafe_allow_html=True)
        output_label = st.radio(
            "Business website output",
            ["Single HTML file — recommended", "Multi-file application"],
            horizontal=True,
            index=0,
            key="website_builder_business_output_format_v1",
        )
        output_format = "single_html" if output_label.startswith("Single") else "multi_file"
        if output_format == "single_html":
            st.success("Your website frontend, page views, CSS and JavaScript will be combined into one index.html file.")
            st.caption("Backend-dependent features such as real accounts, persistent inventory and payment processing need a secure backend integration.")
        else:
            st.info("The generator will create a multi-file application. Use this option when you need backend source code, database integration and server-side workflows.")
    elif builder_mode == "quick":
        output_format = "single_html"
        st.caption("Quick Website always generates exactly one standalone index.html file.")
    else:
        output_format = "multi_file"
        st.caption("Full-Stack Application generates a multi-file project with frontend, backend and database setup.")

    # Keep the capability cards aligned with the selected output. A standalone
    # HTML file does not generate server-side APIs or database source code.
    if output_format == "single_html":
        capability_cards = [
            ("🎨", "Frontend", "Pages, layouts and responsive user experience"),
            ("⚡", "Browser features", "HTML, CSS and JavaScript interactions"),
            ("📄", "One-file delivery", "Easy to preview, edit and download"),
        ]
    else:
        capability_cards = [
            ("🎨", "Frontend", "Pages, layouts and user experience"),
            ("⚙️", "Backend", "Business logic and secure APIs"),
            ("🗄️", "Database", "Persistent application data"),
        ]
    columns = st.columns(3)
    for col, item in zip(columns, capability_cards):
        with col:
            st.markdown(
                f'<div class="wb-card"><div class="wb-card-icon">{item[0]}</div>'
                f'<div class="wb-card-title">{item[1]}</div>'
                f'<div class="wb-card-sub">{item[2]}</div></div>',
                unsafe_allow_html=True,
            )

    try:
        with st.spinner("Loading supported technologies..."):
            stacks = get_stacks()
    except Exception as exc:
        _show_error(exc)
        return

    st.markdown('<div class="wb-heading">Step 2 · Describe your idea</div><div class="wb-sub">Explain the idea, the people who will use it, and the functions it must provide.</div>', unsafe_allow_html=True)
    description = st.text_area(
        "Describe your website",
        placeholder=(
            "Example: Build an online grocery business with customer registration and login, "
            "product categories, search, cart, secure checkout, order history, inventory "
            "management and an admin dashboard. Use a clean green-and-white design."
        ),
        height=190, max_chars=30000, label_visibility="collapsed",
        key="website_builder_description",
    )
    description_length = len(description.strip())
    st.caption(f"{description_length:,}/30,000 characters · Minimum 10 characters")
    with st.expander("Tips for writing a better website prompt"):
        st.markdown(
            "- **Purpose:** What does the business or website offer?\n"
            "- **Audience:** Who will use it?\n"
            "- **Pages:** Which pages should be included?\n"
            "- **Features:** What should visitors be able to do?\n"
            "- **Design:** Mention preferred colours, style and examples.\n"
            "- **Content:** Provide the business name, products and contact details you want shown."
        )

    stack_mode = "automatic"
    frontend = backend = database = "auto"
    if output_format == "single_html":
        st.caption("Single-file output uses HTML, CSS and JavaScript. Framework, backend and database source files are not generated in this format.")
    else:
        st.markdown('<div class="wb-heading">Optional · Choose advanced technologies</div>', unsafe_allow_html=True)
        stack_mode_label = st.radio(
            "Stack selection", ["Automatic — let AI choose", "Custom — I will choose"],
            horizontal=True, label_visibility="collapsed",
            key="website_builder_stack_mode_v2",
        )
        stack_mode = "automatic" if stack_mode_label.startswith("Automatic") else "custom"
        if stack_mode == "automatic":
            if builder_mode == "business":
                st.caption("Suggested starting stack: Next.js + Node.js/Express + MongoDB. AI will adapt its blueprint to your prompt.")
            else:
                st.caption("Suggested starting stack: Next.js + Node.js/Express + PostgreSQL. AI will adapt its blueprint to your prompt.")
        else:
            c1, c2, c3 = st.columns(3)
            front_options = stack_options(stacks["frontend"])
            back_options = {name: value for name, value in stack_options(stacks["backend"]).items() if value != "none"}
            db_options = {name: value for name, value in stack_options(stacks["database"]).items() if value != "none"}
            with c1:
                frontend = front_options[st.selectbox(
                    "🎨 Frontend", list(front_options),
                    index=list(front_options.values()).index("nextjs") if "nextjs" in front_options.values() else 0,
                    key="wb_frontend_v2",
                )]
            with c2:
                backend = back_options[st.selectbox(
                    "⚙️ Backend", list(back_options),
                    index=list(back_options.values()).index("node_express") if "node_express" in back_options.values() else 0,
                    key="wb_backend_v2",
                )]
            with c3:
                db_default = "mongodb" if builder_mode == "business" else "postgresql"
                database = db_options[st.selectbox(
                    "🗄️ Database", list(db_options),
                    index=list(db_options.values()).index(db_default) if db_default in db_options.values() else 0,
                    key="wb_database_v2",
                )]

    st.markdown('<div class="wb-heading">Step 3 · Let AI plan your website</div>', unsafe_allow_html=True)
    st.caption("Tribal AI will turn your description and selected options into a project blueprint. You can review the plan before generating the website.")
    if st.button("✨ Create my website plan", type="primary", use_container_width=True, key="website_builder_generate_plan_v2"):
        if len(description.strip()) < 10:
            st.warning("Please describe your project using at least 10 characters.")
        else:
            request_payload = {
                "description": description.strip(), "builder_mode": builder_mode,
                "mode": stack_mode, "frontend": frontend,
                "backend": backend, "database": database,
                **_current_builder_preferences(builder_mode),
            }
            try:
                with st.spinner("🧠 AI Product Manager is analysing your requirements..."):
                    plan = create_ai_plan(request_payload)
                st.session_state["website_builder_plan_v2"] = plan
                st.session_state["website_builder_plan_signature_v2"] = _plan_signature(builder_mode)
                st.session_state.pop("website_builder_last_generated", None)
                st.success("Your project blueprint is ready.")
            except Exception as exc:
                _show_error(exc)

    plan = st.session_state.get("website_builder_plan_v2")
    if plan and (
        plan.get("builder_mode") != builder_mode
        or plan.get("summary", "") != " ".join(description.split())[:500]
        or st.session_state.get("website_builder_plan_signature_v2") != _plan_signature(builder_mode)
    ):
        # Never generate from a stale blueprint after the prompt or mode changes.
        st.session_state.pop("website_builder_plan_v2", None)
        st.session_state.pop("website_builder_plan_signature_v2", None)
        st.session_state.pop("website_builder_last_generated", None)
        plan = None
    if plan:
        st.divider()
        st.markdown('<div class="wb-heading">Your AI project blueprint</div>', unsafe_allow_html=True)
        mode_names = {"quick": "Quick Website", "business": "Business Website", "fullstack": "Full-Stack Application"}
        st.markdown(
            f'''<div class="wb-result">
            <div class="wb-result-title">📁 {_safe_html(plan.get("project_name", "Website Project"))}</div>
            <p>{_safe_html(plan.get("summary", ""))}</p>
            <span class="wb-tag">Mode: {_safe_html(mode_names.get(plan.get("builder_mode", "quick"), "Quick Website"))}</span>
            {(
                '<span class="wb-tag">Output: Single index.html</span>'
                '<span class="wb-tag">Backend: Not included</span>'
                if output_format == "single_html"
                else (
                    f'<span class="wb-tag">Frontend: {_safe_html(plan.get("frontend", "N/A"))}</span>'
                    f'<span class="wb-tag">Backend: {_safe_html(plan.get("backend", "N/A"))}</span>'
                    f'<span class="wb-tag">Database: {_safe_html(plan.get("database", "N/A"))}</span>'
                )
            )}
            </div>''',
            unsafe_allow_html=True,
        )

        if plan.get("india_business_features"):
            st.markdown("**India business capabilities:** " + ", ".join(plan.get("india_business_features", [])))
        st.markdown("**Website languages:** " + ", ".join(plan.get("site_languages", ["English"])))
        if plan.get("pwa_enabled"):
            st.caption("PWA support is included in the project requirements. Final icons, HTTPS and service-worker testing are still required.")
        if plan.get("reference_url"):
            st.caption("Design reference supplied: " + str(plan.get("reference_url")))

        sections = [
            ("👥 Target Users", "target_users"),
            ("🚀 Core Features", "core_features"),
            ("📄 Application Pages", "pages"),
            ("⚙️ Technical Requirements", "requirements"),
            ("🏗️ Application Architecture", "architecture"),
            ("💡 Assumptions and Integrations", "assumptions"),
        ]
        for heading, key in sections:
            st.markdown(f"### {heading}")
            items = plan.get(key, [])
            if items:
                for item in items:
                    st.markdown(f"- {item}")
            else:
                st.caption("No information provided.")

        st.download_button(
            "⬇️ Download AI Blueprint",
            data=json.dumps(plan, indent=2, ensure_ascii=False),
            file_name="ai_website_blueprint.json", mime="application/json",
            use_container_width=True, key="wb_download_blueprint_v2",
        )

        st.divider()
        st.markdown('<div class="wb-heading">Step 4 · Create your website</div>', unsafe_allow_html=True)
        if output_format == "single_html":
            st.caption("Creates exactly one self-contained index.html with all frontend HTML, CSS, JavaScript and client-side page views combined.")
            default_instructions = (
                "Return exactly one complete index.html. Inline all CSS and JavaScript. "
                "Implement separate client-side page views with hash navigation. Do not use React, "
                "Next.js, JSX, TSX, imports, npm or extra local files. Make all visible frontend "
                "interactions work. Clearly label backend-dependent authentication, payment, inventory, "
                "GST, WhatsApp and order processing as demos or integration points; never claim these "
                "are live without a configured secure backend."
            )
        else:
            st.caption("Creates a multi-file project. Review the generated source, configure the .env.example values and test integrations before production deployment.")
            default_instructions = (
                "Create a complete multi-file project. Include all required source files, setup documentation, "
                "environment variable examples, secure server-side validation and clear loading, empty and error "
                "states. Implement the selected India business features, selected languages and PWA requirements "
                "as described in the blueprint. Do not simulate production authentication, payments or database "
                "writes. Keep external credentials server-side and document setup steps."
            )
        instructions = st.text_area(
            "Additional coding instructions (optional)", placeholder=default_instructions,
            height=100, key="wb_additional_instructions_v2",
        )

        if st.button("🚀 Generate project", type="primary", use_container_width=True, key="wb_generate_source_v2"):
            st.session_state.pop("website_builder_last_generated", None)
            try:
                with st.spinner("🤖 Generating your project and saving its source files. This may take a few minutes..."):
                    result = generate_project(
                        plan,
                        instructions or default_instructions,
                        output_format=output_format,
                    )
                project_data = result.get("project") or result
                actual_provider = (
                    project_data.get("provider") or result.get("provider")
                    or ("groq_standalone" if output_format == "single_html" else "v0")
                ).lower()
                project_data["provider"] = actual_provider
                project_data["output_format"] = project_data.get("output_format") or output_format
                st.session_state["website_builder_last_provider"] = actual_provider
                generated_id = (
                    project_data.get("project_id") or project_data.get("id")
                    or result.get("project_id") or result.get("id")
                )
                if generated_id:
                    detail = load_project_detail(generated_id)
                    detail_project = detail.get("project", detail)
                    raw_source = detail_project.get("source_files") or detail_project.get("files") or {}
                    source_map = _source_file_map(raw_source)
                    project_data["files"] = source_map
                    project_data["source_files"] = source_map
                    project_data.update({k: v for k, v in detail_project.items() if k not in {"files", "source_files"}})
                    project_data["provider"] = actual_provider
                    project_data["output_format"] = project_data.get("output_format") or output_format
                    result["project"] = project_data
                st.session_state["website_builder_last_generated"] = result
                st.session_state[f"wb_generated_{generated_id}_project_metadata"] = project_data
                st.session_state.pop("website_builder_projects", None)
                st.success("Project generated and saved successfully.")
            except Exception as exc:
                _show_error(exc)

        generated = st.session_state.get("website_builder_last_generated")
        if generated:
            project_data = generated.get("project") or generated
            project_id = project_data.get("project_id") or project_data.get("id") or generated.get("project_id") or generated.get("id")
            files = _source_file_map(
                project_data.get("files") or project_data.get("source_files")
                or generated.get("files") or generated.get("source_files") or {}
            )
            if files:
                st.markdown("### ✅ Generation result")
                st.write(f"Files generated: {len(files)}")
                is_single_html = (
                    set(files.keys()) == {"index.html"}
                    or project_data.get("output_format") == "single_html"
                )
                if is_single_html and "index.html" in files:
                    _render_functional_audit(
                        str(project_id) if project_id else None,
                        project_data.get("functional_audit") or generated.get("functional_audit"),
                        f"wb_generated_{project_id or 'latest'}",
                    )
                    html_content = files["index.html"]
                    st.success("Your combined single-file website is ready.")
                    if plan.get("builder_mode") == "business":
                        st.caption("Business Website frontend edition: all page views, styling and browser-side interactions are in index.html. Real accounts, persistent data and payment processing need a backend integration.")
                    code_tab, preview_tab = st.tabs(["</> index.html", "🌐 Live preview"])
                    with code_tab:
                        st.caption("Download and open this file directly in Chrome or Edge. No npm or terminal is required.")
                        st.code(html_content, language="html", line_numbers=True, wrap_lines=False)
                        st.download_button(
                            "⬇️ Download Website (index.html)", data=html_content,
                            file_name="index.html", mime="text/html",
                            key=f"wb_download_{project_id}_single_html_v2", use_container_width=True,
                        )
                    with preview_tab:
                        st.components.v1.html(html_content, height=760, scrolling=True)
                    st.info("This is a standalone frontend. Shared accounts, persistent database records, secure payments and server-side processing require a backend integration.")
                elif project_id:
                    st.success("Your multi-file project is saved. Use the workspace to inspect, edit, preview and download the source files.")
                    archive = io.BytesIO()
                    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zip_file:
                        for path, content in files.items():
                            zip_file.writestr(path, content)
                    st.download_button(
                        "📦 Download complete project (ZIP)", data=archive.getvalue(),
                        file_name=f"{plan.get('project_name', 'tribal-ai-project')}.zip",
                        mime="application/zip", key=f"wb_download_project_{project_id}_v2",
                        use_container_width=True,
                    )
                    st.session_state[f"wb_generated_{project_id}_project_metadata"] = project_data
                    _show_code_workspace(
                        str(project_id), plan.get("project_name", "Generated project"),
                        files, f"wb_generated_{project_id}",
                    )
                else:
                    st.warning("The files were returned, but the saved project ID is missing. Download the files below or refresh My projects.")
                    for filename, content in files.items():
                        with st.expander(filename):
                            st.code(content, language=_code_language(filename), line_numbers=True)
            else:
                st.error("The project was saved, but no source file contents were returned. Open it from My projects or check the backend file reader.")


def show_website_builder():
    """Simple, beginner-first navigation while retaining all advanced studios."""
    apply_design()
    st.session_state.setdefault("wb_site_languages", ["English"])
    st.session_state.setdefault("wb_business_category", "general")
    st.session_state.setdefault("wb_pwa_enabled", False)
    st.session_state.setdefault("wb_reference_url", "")
    st.session_state.setdefault("wb_design_notes", "")
    _workspace_header()

    if not st.session_state.get("auth_token"):
        st.warning("Please sign in to use the AI Website Builder.")
        return

    st.markdown("## What would you like to do?")
    st.caption("Start with a description. Tribal AI will prepare the website for you. You can customize advanced options whenever you need them.")

    # Three clear destinations replace the seven-item technical workspace menu.
    section = st.radio(
        "Main workspace",
        ["Create a website", "My projects", "Advanced settings"],
        horizontal=True,
        key="wb_simple_navigation_v1",
        label_visibility="collapsed",
    )

    if section == "Create a website":
        _show_create_project()
    elif section == "My projects":
        _show_project_library()
    else:
        st.markdown("### Customize your website (optional)")
        st.caption("You can skip these settings. The AI uses sensible defaults if you do.")
        advanced_options = {
            "Business features": _show_business_studio_settings,
            "Website languages": _show_language_studio_settings,
            "Design preferences": _show_design_studio_settings,
            "Mobile experience": _show_mobile_app_studio_settings,
        }
        selected_advanced = st.selectbox(
            "What would you like to customize?",
            list(advanced_options),
            key="wb_advanced_settings_choice_v1",
        )
        advanced_options[selected_advanced]()
