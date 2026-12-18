from pathlib import Path
from uuid import uuid4

import pytest

from backend.project_builder import project_manager


def test_duplicate_project_copies_files_and_version_history(tmp_path, monkeypatch):
    monkeypatch.setattr(project_manager, "STORAGE_ROOT", tmp_path / "projects")
    source_id, copy_id = str(uuid4()), str(uuid4())
    project_manager.write_project_files(source_id, {"index.html": "<h1>Original</h1>"})
    project_manager.update_project_file(source_id, "index.html", "<h1>Updated</h1>")

    project_manager.duplicate_project_directory(source_id, copy_id)

    assert project_manager.read_project_file(copy_id, "index.html") == "<h1>Updated</h1>"
    versions = project_manager.list_file_versions(copy_id, "index.html")
    assert len(versions) == 1
    assert project_manager.read_project_file_version(copy_id, "index.html", versions[0]["version_id"]) == "<h1>Original</h1>"


def test_delete_project_removes_only_selected_project(tmp_path, monkeypatch):
    monkeypatch.setattr(project_manager, "STORAGE_ROOT", tmp_path / "projects")
    project_id, other_id = str(uuid4()), str(uuid4())
    project_manager.write_project_files(project_id, {"index.html": "one"})
    project_manager.write_project_files(other_id, {"index.html": "two"})
    project_manager.delete_project_directory(project_id)
    assert not project_manager.get_project_directory(project_id).exists()
    assert project_manager.read_project_file(other_id, "index.html") == "two"

def test_project_management_routes_are_owner_scoped_and_confirmation_guarded():
    source = Path("backend/project_builder/generator_router.py").read_text(encoding="utf-8")
    assert '@router.patch("/projects/{project_id}")' in source
    assert '@router.post("/projects/{project_id}/duplicate")' in source
    assert '@router.delete("/projects/{project_id}")' in source
    assert "confirm: bool = False" in source
    assert "_require_owned_project(project_id, user_id)" in source
