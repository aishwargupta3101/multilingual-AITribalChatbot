"""Safe local storage for generated project source files with bounded version history."""
from __future__ import annotations

import json
import os
import re
import hashlib
import shutil
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from uuid import UUID, uuid4

DEFAULT_ROOT = Path.home() / "TribalAIProjects"
STORAGE_ROOT = Path(os.getenv("WEBSITE_BUILDER_STORAGE_DIR", str(DEFAULT_ROOT))).expanduser().resolve()
MAX_VERSIONS_PER_FILE = 20


class ProjectStorageError(ValueError):
    pass


def _project_dir(project_id: str) -> Path:
    try:
        safe_id = str(UUID(str(project_id)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ProjectStorageError("Invalid project ID.") from exc
    target = (STORAGE_ROOT / safe_id).resolve()
    if target.parent != STORAGE_ROOT:
        raise ProjectStorageError("Invalid project storage path.")
    return target


def _safe_relative_path(filename: str) -> Path:
    if not isinstance(filename, str) or not filename.strip():
        raise ProjectStorageError("Generated file name is empty.")
    normalized = filename.replace("\\", "/")
    pure = PurePosixPath(normalized)
    if pure.is_absolute() or any(part in ("", ".", "..") for part in pure.parts):
        raise ProjectStorageError(f"Unsafe generated file path: {filename}")
    if re.match(r"^[A-Za-z]:", normalized):
        raise ProjectStorageError("Drive-qualified paths are not allowed.")
    if len(normalized) > 240:
        raise ProjectStorageError("Generated file path is too long.")
    return Path(*pure.parts)


def _safe_destination(project_dir: Path, filename: str) -> Path:
    relative = _safe_relative_path(filename)
    destination = (project_dir / relative).resolve()
    if project_dir.resolve() not in destination.parents:
        raise ProjectStorageError("File path escaped project directory.")
    return destination


def _atomic_write(destination: Path, content: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + f".{uuid4().hex}.tmp")
    try:
        temporary.write_text(content, encoding="utf-8", newline="\n")
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink(missing_ok=True)


def _history_path(project_dir: Path, filename: str) -> Path:
    digest = hashlib.sha256(filename.replace("\\", "/").encode("utf-8")).hexdigest()
    return project_dir / ".tribal_ai_history" / f"{digest}.json"


def _read_history(project_dir: Path, filename: str) -> list[dict]:
    path = _history_path(project_dir, filename)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        raise ProjectStorageError("Project version history is unreadable; current source was not changed.")


def _write_history(project_dir: Path, filename: str, versions: list[dict]) -> None:
    path = _history_path(project_dir, filename)
    _atomic_write(path, json.dumps(versions[-MAX_VERSIONS_PER_FILE:], ensure_ascii=False, indent=2))


def create_project_directory(project_id: str) -> Path:
    project_dir = _project_dir(project_id)
    project_dir.mkdir(parents=True, exist_ok=False)
    return project_dir


def write_project_files(project_id: str, files: dict[str, str]) -> list[str]:
    project_dir = _project_dir(project_id)
    project_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for filename, content in files.items():
        destination = _safe_destination(project_dir, filename)
        if not isinstance(content, str):
            raise ProjectStorageError(f"Invalid content for {filename}.")
        if len(content.encode("utf-8")) > 2_000_000:
            raise ProjectStorageError(f"Generated file is too large: {filename}")
        _atomic_write(destination, content)
        written.append(destination.relative_to(project_dir).as_posix())
    return written


def get_project_directory(project_id: str) -> Path:
    return _project_dir(project_id)


def list_project_files(project_id: str) -> list[str]:
    project_dir = _project_dir(project_id)
    if not project_dir.exists():
        return []
    return sorted(path.relative_to(project_dir).as_posix() for path in project_dir.rglob("*")
                  if path.is_file() and ".tribal_ai_history" not in path.parts)


def read_project_file(project_id: str, filename: str) -> str:
    project_dir = _project_dir(project_id)
    destination = _safe_destination(project_dir, filename)
    if not destination.is_file():
        raise FileNotFoundError("Project file not found.")
    if destination.stat().st_size > 2_000_000:
        raise ProjectStorageError("File is too large to open in the code editor.")
    return destination.read_text(encoding="utf-8")


def list_file_versions(project_id: str, filename: str) -> list[dict]:
    project_dir = _project_dir(project_id)
    _safe_destination(project_dir, filename)
    versions = _read_history(project_dir, filename)
    return [{"version_id": item["version_id"], "created_at": item["created_at"],
             "reason": item.get("reason", "save"), "size": len(item.get("content", ""))}
            for item in reversed(versions)]


def update_project_file(project_id: str, filename: str, content: str, *, reason: str = "save") -> None:
    if not isinstance(content, str):
        raise ProjectStorageError("File content must be text.")
    if len(content.encode("utf-8")) > 2_000_000:
        raise ProjectStorageError("File is too large (2 MB maximum).")
    project_dir = _project_dir(project_id)
    destination = _safe_destination(project_dir, filename)
    if not destination.is_file():
        raise FileNotFoundError("Project file not found.")
    current = destination.read_text(encoding="utf-8")
    if current == content:
        return
    versions = _read_history(project_dir, filename)
    versions.append({"version_id": uuid4().hex, "created_at": datetime.now(timezone.utc).isoformat(),
                     "reason": str(reason)[:40], "content": current})
    # Persist the rollback point before replacing the active source.
    _write_history(project_dir, filename, versions)
    _atomic_write(destination, content)


def read_project_file_version(project_id: str, filename: str, version_id: str) -> str:
    project_dir = _project_dir(project_id)
    _safe_destination(project_dir, filename)
    versions = _read_history(project_dir, filename)
    selected = next((item for item in versions if item.get("version_id") == version_id), None)
    if selected is None or not isinstance(selected.get("content"), str):
        raise FileNotFoundError("Project version was not found. Refresh the version history.")
    return selected["content"]


def restore_project_file_version(project_id: str, filename: str, version_id: str) -> str:
    project_dir = _project_dir(project_id)
    destination = _safe_destination(project_dir, filename)
    if not destination.is_file():
        raise FileNotFoundError("Project file not found.")
    versions = _read_history(project_dir, filename)
    selected = next((item for item in versions if item.get("version_id") == version_id), None)
    if selected is None:
        raise FileNotFoundError("Project version was not found. Refresh the version history.")
    restored = selected.get("content")
    if not isinstance(restored, str):
        raise ProjectStorageError("Selected project version is invalid.")
    update_project_file(project_id, filename, restored, reason="rollback")
    return restored


def duplicate_project_directory(source_project_id: str, destination_project_id: str) -> None:
    """Copy a project including source files and version history to a new ID."""
    source = _project_dir(source_project_id)
    destination = _project_dir(destination_project_id)
    if not source.is_dir():
        raise FileNotFoundError("Project files were not found.")
    if destination.exists():
        raise ProjectStorageError("Destination project already exists.")
    shutil.copytree(source, destination)


def delete_project_directory(project_id: str) -> None:
    """Permanently remove one validated project directory."""
    project_dir = _project_dir(project_id)
    if project_dir.exists():
        shutil.rmtree(project_dir)
