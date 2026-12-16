from pathlib import Path

target = Path("frontend/views/website_builder.py")
if not target.is_file():
    raise SystemExit("Run this script from your Tribal AI project root; website_builder.py was not found.")

source = target.read_text(encoding="utf-8")
original = source

old_provider = (
    '    provider = (\n'
    '        project_detail.get("provider")\n'
    '        or st.session_state.get("website_builder_open_project", {}).get("provider")\n'
    '        or ""\n'
    '    ).lower()'
)
new_provider = (
    '    provider = (\n'
    '        project_detail.get("provider")\n'
    '        or st.session_state.get("website_builder_open_project", {}).get("provider")\n'
    '        or st.session_state.get("website_builder_last_provider")\n'
    '        or os.getenv("WEBSITE_GENERATOR_PROVIDER", "")\n'
    '    ).lower()'
)
source = source.replace(old_provider, new_provider)

old_result = '                    project_data = result.get("project") or result\n                    generated_id = ('
new_result = (
    '                    project_data = result.get("project") or result\n'
    '                    actual_provider = (\n'
    '                        project_data.get("provider")\n'
    '                        or result.get("provider")\n'
    '                        or os.getenv("WEBSITE_GENERATOR_PROVIDER", "v0")\n'
    '                    ).lower()\n'
    '                    project_data["provider"] = actual_provider\n'
    '                    st.session_state["website_builder_last_provider"] = actual_provider\n'
    '                    generated_id = ('
)
if old_result not in source:
    raise SystemExit("Could not locate generation response block. No file changed.")
source = source.replace(old_result, new_result, 1)

old_preview = (
    '                        if project_data.get("provider") == "v0":\n'
    '                            code_tab, preview_tab = st.tabs(["</> Code", "🌐 Live preview"])\n'
    '                            with preview_tab:\n'
    '                                _render_docker_preview(str(project_id), height=760)'
)
new_preview = (
    '                        if project_data.get("provider") == "v0":\n'
    '                            code_tab, preview_tab = st.tabs(["</> Code", "🌐 Live preview"])\n'
    '                            with preview_tab:\n'
    '                                _render_live_preview(str(project_id), height=760)'
)
if old_preview not in source:
    raise SystemExit("Could not locate v0 preview block. No file changed.")
source = source.replace(old_preview, new_preview, 1)

if source == original:
    raise SystemExit("No changes were made; current file may already contain the fix.")

target.write_text(source, encoding="utf-8")
print("Updated frontend/views/website_builder.py")
print("v0 multi-file result now calls the v0 hosted preview.")
print("Provider is recorded and workspace detection has a fallback.")
print("Static Docker preview remains for single index.html projects.")
