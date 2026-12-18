import pytest

from backend.project_builder.code_repair import repair_invalid_generated_files


@pytest.mark.asyncio
async def test_repairs_only_files_with_javascript_syntax_errors():
    files = {"index.html": "<script>broken()</script>", "styles.css": "body{}"}
    validation = {"valid": False, "errors": [
        {"file": "index.html", "message": "Inline script #1: JavaScript syntax error: unexpected token"}
    ]}
    calls = []

    async def fake_repair(filename, content, instruction):
        calls.append((filename, content, instruction))
        return "<script>const ready = true;</script>"

    updated, report = await repair_invalid_generated_files(files, validation, fake_repair)
    assert updated["index.html"] == "<script>const ready = true;</script>"
    assert updated["styles.css"] == "body{}"
    assert report["attempted"] == ["index.html"]
    assert report["repaired"] == ["index.html"]
    assert len(calls) == 1
    assert "Preserve the existing design" in calls[0][2]


@pytest.mark.asyncio
async def test_does_not_attempt_repair_for_unsafe_path_or_non_syntax_errors():
    files = {"../index.html": "<html></html>"}
    validation = {"valid": False, "errors": [
        {"file": "../index.html", "message": "Unsafe relative file path."}
    ]}
    async def should_not_run(*args):
        raise AssertionError("Repair should not run")
    updated, report = await repair_invalid_generated_files(files, validation, should_not_run)
    assert updated == files
    assert report["attempted"] == []


@pytest.mark.asyncio
async def test_preserves_original_when_repair_provider_fails():
    original = "const x = ;"
    files = {"app.js": original}
    validation = {"valid": False, "errors": [
        {"file": "app.js", "message": "JavaScript syntax error: unexpected token"}
    ]}
    async def fail(*args):
        raise RuntimeError("provider unavailable")
    updated, report = await repair_invalid_generated_files(files, validation, fail)
    assert updated["app.js"] == original
    assert report["repaired"] == []
    assert report["failures"][0]["file"] == "app.js"


@pytest.mark.asyncio
async def test_limits_repair_attempts_to_three_files():
    files = {f"file{i}.js": "broken" for i in range(5)}
    validation = {"valid": False, "errors": [
        {"file": f"file{i}.js", "message": "JavaScript syntax error: unexpected token"}
        for i in range(5)
    ]}
    async def fix(filename, content, instruction):
        return "const ok = true;"
    updated, report = await repair_invalid_generated_files(files, validation, fix)
    assert len(report["attempted"]) == 3
    assert updated["file3.js"] == "broken"
    assert updated["file4.js"] == "broken"
