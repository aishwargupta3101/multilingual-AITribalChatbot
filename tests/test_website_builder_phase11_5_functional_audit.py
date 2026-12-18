from backend.project_builder.website_functional_audit import audit_generated_project


def test_single_html_missing_entrypoint_is_error():
    result = audit_generated_project({"styles.css": "body{}"}, "single_html")
    assert result["summary"]["errors"] == 1
    assert result["issues"][0]["code"] == "missing_single_file_entrypoint"


def test_local_missing_script_is_reported():
    result = audit_generated_project({
        "index.html": '<!doctype html><html><head></head><body><script src="app.js"></script></body></html>'
    }, "single_html")
    assert any(item["code"] == "missing_local_reference" for item in result["issues"])


def test_form_without_action_or_handler_is_reported():
    result = audit_generated_project({
        "index.html": '<!doctype html><html><body><form><input name="email"><button>Send</button></form></body></html>'
    }, "single_html")
    assert any(item["code"] == "form_without_submission_path" for item in result["issues"])


def test_submit_handler_satisfies_static_form_handler_check():
    result = audit_generated_project({
        "index.html": '<!doctype html><html><body><form id="f"><button type="submit">Send</button></form><script src="app.js"></script></body></html>',
        "app.js": 'document.querySelector("#f").addEventListener("submit", (event) => event.preventDefault());',
    }, "single_html")
    assert not any(item["code"] == "form_without_submission_path" for item in result["issues"])


def test_placeholder_anchor_is_reported():
    result = audit_generated_project({
        "index.html": '<!doctype html><html><body><a href="#">Click</a></body></html>'
    }, "single_html")
    assert any(item["code"] == "placeholder_anchor" for item in result["issues"])


def test_missing_fragment_target_is_reported():
    result = audit_generated_project({
        "index.html": '<!doctype html><html><body><a href="#contact">Contact</a></body></html>'
    }, "single_html")
    assert any(item["code"] == "missing_fragment_target" for item in result["issues"])


def test_missing_image_alt_is_reported():
    result = audit_generated_project({
        "index.html": '<!doctype html><html><body><img src="hero.png"></body></html>',
        "hero.png": "not actually parsed as an image",
    }, "single_html")
    assert any(item["code"] == "image_missing_alt" for item in result["issues"])


def test_react_project_checks_entrypoint_and_scripts():
    result = audit_generated_project({
        "package.json": '{"dependencies":{"react":"^18.0.0"},"scripts":{"build":"vite build"}}',
        "src/main.jsx": "import App from \"./App.jsx\";",
        "src/App.jsx": "export default function App(){ return null; }",
    }, "multi_file")
    assert not any(item["code"] == "react_entry_missing" for item in result["issues"])


def test_external_assets_are_not_flagged_as_missing_local_files():
    result = audit_generated_project({
        "index.html": '<!doctype html><html><head><script src="https://cdn.example/app.js"></script></head><body></body></html>'
    }, "single_html")
    assert not any(item["code"] == "missing_local_reference" for item in result["issues"])


def test_audit_is_diagnostic_and_explains_runtime_limitations():
    result = audit_generated_project({
        "index.html": '<!doctype html><html><body><h1>Hello</h1></body></html>'
    }, "single_html")
    assert result["scope"] == "static_source_inspection"
    assert any("does not execute" in item for item in result["limitations"])
