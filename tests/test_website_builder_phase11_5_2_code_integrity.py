import shutil

import pytest

from backend.project_builder.code_validator import validate_generated_files


def test_rejects_invalid_standalone_javascript_when_node_is_available():
    if not shutil.which("node"):
        pytest.skip("Node.js is not installed")
    result = validate_generated_files({"app.js": 'const products = [{name: "TV"} {name: "Earbuds"}];'})
    assert result["valid"] is False
    assert any("JavaScript syntax error" in item["message"] for item in result["errors"])


def test_accepts_valid_javascript_when_node_is_available():
    if not shutil.which("node"):
        pytest.skip("Node.js is not installed")
    result = validate_generated_files({"app.js": 'const products = [{name: "TV"}, {name: "Earbuds"}];'})
    assert result["valid"] is True


def test_rejects_invalid_inline_html_script_when_node_is_available():
    if not shutil.which("node"):
        pytest.skip("Node.js is not installed")
    html = """<!doctype html><html><body><script>
    const products = [{name: "TV"} {name: "Earbuds"}];
    </script></body></html>"""
    result = validate_generated_files({"index.html": html})
    assert result["valid"] is False
    assert any("Inline script #1" in item["message"] for item in result["errors"])


def test_accepts_valid_inline_html_script_when_node_is_available():
    if not shutil.which("node"):
        pytest.skip("Node.js is not installed")
    html = """<!doctype html><html><body><script>
    const products = [{name: "TV"}, {name: "Earbuds"}];
    </script></body></html>"""
    result = validate_generated_files({"index.html": html})
    assert result["valid"] is True


def test_skips_non_executable_json_script_blocks():
    html = """<!doctype html><html><body>
    <script type="application/ld+json">{"name":"Store"}</script>
    </body></html>"""
    result = validate_generated_files({"index.html": html})
    assert result["valid"] is True


def test_reports_jsx_compiler_limitation_as_warning():
    result = validate_generated_files({"src/App.jsx": "export default function App(){ return <main/> }"})
    assert result["valid"] is True
    assert any("JSX/TypeScript requires" in item["message"] for item in result["warnings"])
