"""Safe local storage for generated project source files.

Generated projects are stored outside the Tribal AI application repository.
This module reads and writes source files only; it never executes generated code.
"""
from __future__ import annotations

import os
import re
from pathlib import Path, PurePosixPath
from uuid import UUID

DEFAULT_ROOT = Path.home() / "TribalAIProjects"
STORAGE_ROOT = Path(os.getenv("WEBSITE_BUILDER_STORAGE_DIR", str(DEFAULT_ROOT))).expanduser().resolve()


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
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding="utf-8", newline="\n")
        written.append(destination.relative_to(project_dir).as_posix())
    return written


def get_project_directory(project_id: str) -> Path:
    return _project_dir(project_id)


def list_project_files(project_id: str) -> list[str]:
    project_dir = _project_dir(project_id)
    if not project_dir.exists():
        return []
    return sorted(path.relative_to(project_dir).as_posix() for path in project_dir.rglob("*") if path.is_file())


def read_project_file(project_id: str, filename: str) -> str:
    project_dir = _project_dir(project_id)
    destination = _safe_destination(project_dir, filename)
    if not destination.is_file():
        raise FileNotFoundError("Project file not found.")
    if destination.stat().st_size > 2_000_000:
        raise ProjectStorageError("File is too large to open in the code editor.")
    return destination.read_text(encoding="utf-8")


def update_project_file(project_id: str, filename: str, content: str) -> None:
    if not isinstance(content, str):
        raise ProjectStorageError("File content must be text.")
    if len(content.encode("utf-8")) > 2_000_000:
        raise ProjectStorageError("File is too large (2 MB maximum).")
    project_dir = _project_dir(project_id)
    destination = _safe_destination(project_dir, filename)
    if not destination.is_file():
        raise FileNotFoundError("Project file not found.")
    destination.write_text(content, encoding="utf-8", newline="\n")
