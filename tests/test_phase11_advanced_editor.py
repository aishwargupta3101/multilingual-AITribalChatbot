from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from uuid import uuid4


def load_manager(tmp_path, monkeypatch):
    monkeypatch.setenv("WEBSITE_BUILDER_STORAGE_DIR", str(tmp_path / "storage"))
    source = Path(__file__).parents[1] / "backend" / "project_builder" / "project_manager.py"
    spec = importlib.util.spec_from_file_location("phase11_project_manager_test", source)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def test_save_creates_recoverable_snapshot_and_restore(tmp_path, monkeypatch):
    manager = load_manager(tmp_path, monkeypatch)
    project_id = str(uuid4())
    manager.write_project_files(project_id, {"index.html": "<html><body>v1</body></html>"})
    manager.update_project_file(project_id, "index.html", "<html><body>v2</body></html>")
    versions = manager.list_file_versions(project_id, "index.html")
    assert len(versions) == 1
    assert manager.read_project_file_version(project_id, "index.html", versions[0]["version_id"]) == "<html><body>v1</body></html>"
    restored = manager.restore_project_file_version(project_id, "index.html", versions[0]["version_id"])
    assert restored == "<html><body>v1</body></html>"
    assert manager.read_project_file(project_id, "index.html") == restored
    assert len(manager.list_file_versions(project_id, "index.html")) == 2


def test_identical_save_does_not_create_duplicate_version(tmp_path, monkeypatch):
    manager = load_manager(tmp_path, monkeypatch)
    project_id = str(uuid4())
    content = "<html><body>same</body></html>"
    manager.write_project_files(project_id, {"index.html": content})
    manager.update_project_file(project_id, "index.html", content)
    assert manager.list_file_versions(project_id, "index.html") == []


def test_history_is_bounded_to_twenty_versions(tmp_path, monkeypatch):
    manager = load_manager(tmp_path, monkeypatch)
    project_id = str(uuid4())
    manager.write_project_files(project_id, {"index.html": "0"})
    for value in range(1, 25):
        manager.update_project_file(project_id, "index.html", str(value))
    assert len(manager.list_file_versions(project_id, "index.html")) == 20


def test_history_files_are_not_exposed_as_project_source(tmp_path, monkeypatch):
    manager = load_manager(tmp_path, monkeypatch)
    project_id = str(uuid4())
    manager.write_project_files(project_id, {"index.html": "v1"})
    manager.update_project_file(project_id, "index.html", "v2")
    assert manager.list_project_files(project_id) == ["index.html"]


def test_frontend_contains_visual_editor_undo_redo_and_history_controls():
    source = (Path(__file__).parents[1] / "frontend" / "views" / "website_builder.py").read_text(encoding="utf-8")
    assert "Advanced Visual Editor" in source
    assert "Apply visual settings to draft" in source
    assert "↶ Undo" in source and "↷ Redo" in source
    assert "Version History & Rollback" in source
    assert "request_ai_file_edit" in source  # existing Qwen3 route is preserved
    assert "groq_standalone" in source and "provider == \"v0\"" in source


def test_router_has_owner_scoped_version_and_validation_routes():
    source = (Path(__file__).parents[1] / "backend" / "project_builder" / "generator_router.py").read_text(encoding="utf-8")
    assert '@router.get("/projects/{project_id}/files/versions")' in source
    assert '@router.post("/projects/{project_id}/files/restore")' in source
    assert "await _require_owned_project(project_id, _user_id(user))" in source
    assert "edited file did not pass validation; the saved source was preserved" in source
