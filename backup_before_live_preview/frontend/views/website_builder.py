import os
import json
import io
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
    .wb-heading{font-size:21px;font-weight:750;color:#173e29;margin:25px 0 5px}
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


def create_ai_plan(payload):
    response = requests.post(AI_PLAN_URL, json=payload, timeout=240)
    response.raise_for_status()
    return response.json()


def generate_project(blueprint, instructions=""):
    payload = {
        "blueprint": blueprint,
        "additional_instructions": instructions.strip()
    }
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


def request_ai_file_edit(project_id, filename, instruction):
    return _request(
        "POST",
        PROJECT_EDIT_URL.format(project_id=project_id),
        payload={"filename": filename, "instruction": instruction},
        timeout=300,
    )


def _show_code_workspace(project_id, project_name, files, state_key):
    """Editable source workspace with embedded HTML preview and Qwen3 edits."""
    if not files:
        st.info("No source files are available in this project.")
        return

    st.divider()
    st.markdown("## 🧑‍💻 Website Studio Workspace")
    st.caption(
        f"Editing {project_name}. Changes are saved to your existing project."
    )

    filenames = sorted(files.keys())
    selected = st.selectbox(
        "Select project file", filenames, key=f"{state_key}_selected_file"
    )
    revision_key = f"{state_key}_revision_{selected}"
    revision = st.session_state.get(revision_key, 0)
    editor_key = f"{state_key}_editor_{selected}_{revision}"

    left, right = st.columns([1, 1], gap="large")
    with left:
        st.markdown(f"### </> {selected}")
        edited_content = st.text_area(
            "Source code",
            value=files[selected],
            height=570,
            key=editor_key,
            label_visibility="collapsed",
        )

        if st.button(
            "💾 Save changes", type="primary", use_container_width=True,
            key=f"{state_key}_save_{selected}",
        ):
            try:
                save_project_file(project_id, selected, edited_content)
                files[selected] = edited_content
                st.success("Source file saved successfully.")
            except Exception as exc:
                _show_error(exc)

        st.download_button(
            "⬇️ Download selected file",
            data=edited_content,
            file_name=selected.split("/")[-1],
            key=f"{state_key}_download_{selected}",
            use_container_width=True,
        )

    with right:
        st.markdown("### 🌐 Live Website Preview")
        project_detail = st.session_state.get(
            f"{state_key}_project_metadata", {}
        )
        provider = project_detail.get("provider", "")
        if provider == "v0":
            _render_live_preview(project_id, height=650)
        else:
            preview_content = None
            if selected.lower().endswith((".html", ".htm")):
                preview_content = edited_content
            elif "index.html" in files:
                preview_content = files["index.html"]

            if preview_content is not None:
                st.caption("HTML preview is rendered in an embedded browser frame.")
                st.components.v1.html(
                    preview_content, height=650, scrolling=True
                )
            else:
                st.info(
                    "This project has no HTML entry file or v0 preview. "
                    "Framework projects need an isolated preview provider."
                )

    st.divider()
    st.markdown("### ✨ Ask Qwen3 to modify this file")
    instruction_key = f"{state_key}_instruction_{selected}"
    instruction = st.text_area(
        "Describe the change",
        placeholder=(
            "Example: Improve the mobile layout, make the navigation sticky, "
            "and add a responsive product search."
        ),
        height=100,
        key=instruction_key,
    )

    if st.button(
        "🤖 Apply AI changes", type="primary", use_container_width=True,
        key=f"{state_key}_ai_apply_{selected}",
    ):
        if len(instruction.strip()) < 3:
            st.warning("Please describe the change you want.")
        else:
            try:
                with st.spinner("Qwen3 is revising the selected source file..."):
                    result = request_ai_file_edit(
                        project_id, selected, instruction.strip()
                    )
                revised = result.get("content")
                if not isinstance(revised, str) or not revised.strip():
                    raise RuntimeError("Qwen3 returned no revised source code.")
                files[selected] = revised
                # A new widget key loads the revised text without mutating a widget
                # value after it has been instantiated in this Streamlit run.
                st.session_state[revision_key] = revision + 1
                st.success("AI changes were saved. Refreshing the editor...")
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
        st.markdown(f"### 🧑‍💻 Source code: {opened.get('project_name', 'Project')}")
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


def show_website_builder():
    apply_design()
    st.markdown("""
    <div class="wb-hero">
      <div class="wb-badge">✨ TRIBAL AI • CREATIVE STUDIO</div>
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:18px">
        <div>
          <div class="wb-title">AI Website Builder</div>
          <div class="wb-description">Describe your idea, review an AI-generated blueprint, and generate a starter project with source files saved to your account.</div>
        </div>
        <div class="wb-icon">🛠️</div>
      </div>
    </div>
    """, unsafe_allow_html=True)

    if not st.session_state.get("auth_token"):
        st.warning("Please sign in to use the AI Website Builder.")
        return

    tabs = st.tabs(["✨ Create a project", "📁 My projects"])

    with tabs[0]:
        columns = st.columns(3)
        for col, item in zip(columns, [
            ("🎨", "Frontend", "Build the user experience"),
            ("⚙️", "Backend", "Power application logic"),
            ("🗄️", "Database", "Store application data")
        ]):
            with col:
                st.markdown(
                    f'<div class="wb-card"><div class="wb-card-icon">{item[0]}</div>'
                    f'<div class="wb-card-title">{item[1]}</div>'
                    f'<div class="wb-card-sub">{item[2]}</div></div>',
                    unsafe_allow_html=True
                )

        try:
            with st.spinner("Loading supported technologies..."):
                stacks = get_stacks()
        except Exception as exc:
            _show_error(exc)
            return

        st.markdown('<div class="wb-heading">01. Describe your project</div><div class="wb-sub">Explain what you want to build, who will use it, and what it should do.</div>', unsafe_allow_html=True)
        description = st.text_area(
            "Project requirements",
            placeholder="Example: Build a modern grocery e-commerce website with customer login, product catalogue, search, cart, checkout, order tracking and an admin dashboard.",
            height=190,
            max_chars=30000,
            label_visibility="collapsed",
            key="website_builder_description"
        )

        st.markdown('<div class="wb-heading">02. Choose development mode</div>', unsafe_allow_html=True)
        mode_label = st.radio(
            "Development mode", ["Automatic", "Custom"],
            horizontal=True, label_visibility="collapsed",
            key="website_builder_mode"
        )
        mode = "automatic" if mode_label == "Automatic" else "custom"
        frontend = backend = database = "auto"

        if mode == "Automatic":
            st.info("AI Product Manager will select a suitable technology stack.")
        else:
            c1, c2, c3 = st.columns(3)
            front_options = stack_options(stacks["frontend"])
            back_options = stack_options(stacks["backend"])
            db_options = stack_options(stacks["database"])
            with c1:
                frontend = front_options[st.selectbox("🎨 Frontend", list(front_options), key="wb_frontend")]
            with c2:
                backend = back_options[st.selectbox("⚙️ Backend", list(back_options), key="wb_backend")]
            with c3:
                database = db_options[st.selectbox("🗄️ Database", list(db_options), key="wb_database")]

        st.markdown('<div class="wb-heading">03. Generate your AI blueprint</div>', unsafe_allow_html=True)
        if st.button("✨ Generate AI Website Blueprint", type="primary", use_container_width=True, key="website_builder_generate_plan"):
            if len(description.strip()) < 10:
                st.warning("Please describe your project using at least 10 characters.")
            else:
                request_payload = {
                    "description": description.strip(),
                    "mode": mode,
                    "frontend": frontend,
                    "backend": backend,
                    "database": database
                }
                try:
                    with st.spinner("🧠 AI Product Manager is analysing your requirements..."):
                        plan = create_ai_plan(request_payload)
                    st.session_state["website_builder_plan"] = plan
                    st.success("Your AI blueprint is ready.")
                except Exception as exc:
                    _show_error(exc)

        plan = st.session_state.get("website_builder_plan")
        if plan:
            st.divider()
            st.markdown('<div class="wb-heading">Your AI Website Blueprint</div>', unsafe_allow_html=True)
            st.markdown(
                f"""<div class="wb-result">
                <div class="wb-result-title">📁 {plan.get("project_name", "Website Project")}</div>
                <p>{plan.get("summary", "")}</p>
                <span class="wb-tag">Frontend: {plan.get("frontend", "N/A")}</span>
                <span class="wb-tag">Backend: {plan.get("backend", "N/A")}</span>
                <span class="wb-tag">Database: {plan.get("database", "N/A")}</span>
                </div>""",
                unsafe_allow_html=True
            )

            sections = [
                ("👥 Target Users", "target_users"),
                ("🚀 Core Features", "core_features"),
                ("📄 Application Pages", "pages"),
                ("⚙️ Technical Requirements", "requirements"),
                ("🏗️ Application Architecture", "architecture"),
                ("💡 Assumptions", "assumptions")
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
                file_name="ai_website_blueprint.json",
                mime="application/json",
                use_container_width=True
            )

            st.divider()
            st.markdown('<div class="wb-heading">04. Generate source code</div><div class="wb-sub">Create a starter project from the approved blueprint. Generated files are saved to your project workspace; they are not executed automatically.</div>', unsafe_allow_html=True)
            instructions = st.text_area(
                "Additional coding instructions (optional)",
                placeholder="Example: Use a clean green-and-white design, reusable components, input validation and clear README setup instructions.",
                height=100,
                key="wb_additional_instructions"
            )

            if st.button("🚀 Generate Complete Project", type="primary", use_container_width=True, key="wb_generate_source"):
                try:
                    with st.spinner("🤖 Generating project files with the local coding model. This may take a few minutes..."):
                        result = generate_project(plan, instructions)
                    # Generation originally returned only file paths. Fetch the
                    # authenticated project detail so the UI receives source text.
                    project_data = result.get("project") or result
                    generated_id = (
                        project_data.get("project_id")
                        or project_data.get("id")
                        or result.get("project_id")
                        or result.get("id")
                    )
                    if generated_id:
                        detail = load_project_detail(generated_id)
                        detail_project = detail.get("project", detail)
                        raw_source = (
                            detail_project.get("source_files")
                            or detail_project.get("files")
                            or {}
                        )
                        source_map = _source_file_map(raw_source)
                        project_data["files"] = source_map
                        project_data["source_files"] = source_map
                        result["project"] = project_data
                    st.session_state["website_builder_last_generated"] = result
                    st.session_state[
                        f"wb_generated_{generated_id}_project_metadata"
                    ] = project_data
                    st.session_state.pop("website_builder_projects", None)
                    st.success("Project generated and saved successfully.")
                except Exception as exc:
                    _show_error(exc)

            generated = st.session_state.get("website_builder_last_generated")
            if generated:
                # The API response nests generated metadata under "project".
                # Keep compatibility with either response shape.
                project_data = generated.get("project") or generated
                st.markdown("### ✅ Generation result")

                project_id = (
                    project_data.get("project_id")
                    or project_data.get("id")
                    or generated.get("project_id")
                    or generated.get("id")
                )
                if project_id:
                    st.caption("Project ID")
                    st.code(str(project_id), language="text")

                files = (
                    project_data.get("files")
                    or project_data.get("source_files")
                    or generated.get("files")
                    or generated.get("source_files")
                    or {}
                )
                file_count = (
                    project_data.get("file_count")
                    or generated.get("file_count")
                    or (len(files) if isinstance(files, (dict, list)) else 0)
                )

                st.write(f"Files generated: {file_count}")

                files = _source_file_map(files)
                if files:
                    st.success("Your source code is ready. Select Code to inspect and copy it.")
                    if len(files) == 1 and "index.html" in files:
                        code_tab, preview_tab = st.tabs(["</> Code", "Live preview"])
                        with code_tab:
                            st.markdown("#### index.html")
                            st.caption("Complete HTML, CSS and JavaScript in one file. Use the copy icon in the code panel.")
                            st.code(files["index.html"], language="html", line_numbers=True, wrap_lines=False)
                            st.download_button(
                                "⬇️ Download index.html",
                                data=files["index.html"],
                                file_name="index.html",
                                mime="text/html",
                                key=f"wb_download_{project_id}_index_html",
                            )
                        with preview_tab:
                            if project_data.get("provider") == "v0":
                                st.session_state[
                                    f"wb_generated_{project_id}_project_metadata"
                                ] = project_data
                                _render_live_preview(project_id, height=760)
                            else:
                                st.caption("HTML preview runs in an embedded browser frame.")
                                st.components.v1.html(
                                    files["index.html"], height=760, scrolling=True
                                )
                    else:
                        if project_data.get("provider") == "v0":
                            code_tab, preview_tab = st.tabs(["</> Code", "🌐 Live preview"])
                            with preview_tab:
                                st.session_state[
                                    f"wb_generated_{project_id}_project_metadata"
                                ] = project_data
                                _render_live_preview(project_id, height=760)
                            with code_tab:
                                file_tabs = st.tabs([f"</> {name}" for name in files])
                                for (filename, file_content), file_tab in zip(files.items(), file_tabs):
                                    with file_tab:
                                        st.caption(f"{filename} · {len(file_content):,} characters")
                                        st.code(
                                            file_content,
                                            language=_code_language(filename),
                                            line_numbers=True,
                                            wrap_lines=False,
                                        )
                                        st.download_button(
                                            "⬇️ Download file",
                                            data=file_content,
                                            file_name=filename.split("/")[-1],
                                            key=f"wb_download_{project_id}_{filename}",
                                        )
                        else:
                            file_tabs = st.tabs([f"</> {name}" for name in files])
                            for (filename, file_content), file_tab in zip(files.items(), file_tabs):
                                with file_tab:
                                    st.caption(f"{filename} · {len(file_content):,} characters")
                                    st.code(
                                        file_content,
                                        language=_code_language(filename),
                                        line_numbers=True,
                                        wrap_lines=False,
                                    )
                                    st.download_button(
                                        f"⬇️ Download {filename}",
                                        data=file_content,
                                        file_name=filename.split("/")[-1],
                                        key=f"wb_download_{project_id}_{filename}",
                                    )

                    archive = io.BytesIO()
                    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zip_file:
                        for path, content in files.items():
                            zip_file.writestr(path, content)
                    st.download_button(
                        "📦 Download complete project (ZIP)",
                        data=archive.getvalue(),
                        file_name=f"{project_data.get('project_name', 'website').replace(' ', '_')}_source.zip",
                        mime="application/zip",
                        key=f"wb_source_zip_{project_id}",
                    )
                    if project_id:
                        _show_code_workspace(
                            str(project_id),
                            project_data.get("project_name", "Website"),
                            files,
                            f"wb_generated_{project_id}",
                        )
                else:
                    st.error(
                        "The project was saved, but the API did not return source contents. "
                        "Restart FastAPI after installing the backend patch, then open the project again."
                    )

    with tabs[1]:
        _show_project_library()
