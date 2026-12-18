from backend.project_builder.project_quality import validate_project_completeness


def test_accepts_complete_single_html_project():
    result = validate_project_completeness(
        {"index.html": "<!doctype html><html><body>Hi</body></html>"},
        "single_html",
    )
    assert result["valid"] is True
    assert result["errors"] == []


def test_rejects_single_html_with_extra_files():
    result = validate_project_completeness(
        {"index.html": "<html></html>", "style.css": "body{}"},
        "single_html",
    )
    assert result["valid"] is False


def test_rejects_empty_single_html():
    result = validate_project_completeness({"index.html": "  "}, "single_html")
    assert result["valid"] is False
    assert "empty" in result["errors"][0]["message"]


def test_accepts_multi_file_with_entrypoint():
    result = validate_project_completeness(
        {"package.json": "{}", "src/main.tsx": "export default function App() {}"},
        "multi_file",
    )
    assert result["valid"] is True


def test_rejects_multi_file_without_entrypoint():
    result = validate_project_completeness(
        {"styles.css": "body{}", "utils.js": "export const x = 1"},
        "multi_file",
    )
    assert result["valid"] is False
    assert any("entrypoint" in item["message"] for item in result["errors"])


def test_warns_when_documentation_and_tests_are_missing():
    result = validate_project_completeness(
        {"index.html": "<html></html>", "styles.css": "body{}"},
        "multi_file",
    )
    assert result["valid"] is True
    assert len(result["warnings"]) == 2


def test_rejects_duplicate_case_normalized_paths():
    result = validate_project_completeness(
        {"index.html": "<html></html>", "INDEX.HTML": "<html></html>"},
        "multi_file",
    )
    assert result["valid"] is False
    assert any("Duplicate" in item["message"] for item in result["errors"])


def test_rejects_unsupported_output_format():
    result = validate_project_completeness({"index.html": "<html></html>"}, "zip")
    assert result["valid"] is False


def test_rejects_too_many_files():
    files = {"index.html": "<html></html>", "package.json": "{}"}
    files.update({f"assets/{i}.txt": "x" for i in range(199)})
    result = validate_project_completeness(files, "multi_file")
    assert result["valid"] is False
    assert any("more than" in item["message"] for item in result["errors"])
