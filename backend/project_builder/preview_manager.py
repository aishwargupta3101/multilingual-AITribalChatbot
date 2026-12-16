"""Docker-isolated static preview runner for Website Builder projects.

This first local implementation serves saved static HTML/CSS/JS files.
It does not execute generated application code inside the FastAPI process.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from uuid import UUID

from backend.project_builder.project_manager import (
    ProjectStorageError,
    get_project_directory,
)

IMAGE = os.getenv("WEBSITE_PREVIEW_IMAGE", "nginx:alpine")
CONTAINER_PREFIX = "tribal-wb-preview-"


class PreviewError(RuntimeError):
    """Raised when Docker preview cannot be started or inspected."""


def _container_name(project_id: str) -> str:
    try:
        safe_id = UUID(str(project_id)).hex
    except (ValueError, TypeError, AttributeError) as exc:
        raise PreviewError("Invalid project ID.") from exc
    return f"{CONTAINER_PREFIX}{safe_id}"


def _docker(args: list[str], timeout: int = 60) -> str:
    try:
        result = subprocess.run(
            ["docker", *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            shell=False,
        )
    except FileNotFoundError as exc:
        raise PreviewError(
            "Docker CLI was not found. Start Docker Desktop and verify `docker --version` in PowerShell."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise PreviewError("Docker did not respond before the preview operation timed out.") from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "Unknown Docker error").strip()
        raise PreviewError(detail[-1800:])
    return result.stdout.strip()


def _existing_preview_url(name: str) -> str | None:
    check = subprocess.run(
        ["docker", "inspect", "--format", "{{.State.Running}}", name],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
        shell=False,
    )
    if check.returncode != 0 or check.stdout.strip().lower() != "true":
        return None

    mapping = _docker(["port", name, "80/tcp"], timeout=15)
    # With 127.0.0.1::80, Docker returns 127.0.0.1:<ephemeral-port>.
    first = mapping.splitlines()[0].strip() if mapping else ""
    host, separator, port = first.rpartition(":")
    if not separator or not port.isdigit():
        return None
    return f"http://127.0.0.1:{port}"


def start_static_preview(project_id: str) -> dict[str, str]:
    """Start/reuse a constrained nginx container for a saved static project."""
    try:
        project_dir = get_project_directory(project_id).resolve()
    except ProjectStorageError as exc:
        raise PreviewError(str(exc)) from exc

    index_file = project_dir / "index.html"
    if not index_file.is_file():
        raise PreviewError(
            "This project does not have a root index.html. "
            "The initial Docker preview supports static HTML projects; framework build support is the next phase."
        )

    name = _container_name(project_id)
    existing = _existing_preview_url(name)
    if existing:
        return {"preview_url": existing, "container_name": name, "status": "running"}

    # Remove a stale stopped container with the same project-specific name.
    subprocess.run(
        ["docker", "rm", "-f", name],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
        shell=False,
    )

    # Docker Desktop accepts forward-slash Windows paths in --mount sources.
    mount_source = str(project_dir).replace("\\", "/")
    _docker(
        [
            "run", "-d",
            "--name", name,
            "--label", "tribal.website-builder=true",
            "--label", f"tribal.project-id={project_id}",
            "--publish", "127.0.0.1::80",
            "--memory", "128m",
            "--memory-swap", "128m",
            "--cpus", "0.50",
            "--pids-limit", "64",
            "--read-only",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges:true",
            "--tmpfs", "/var/cache/nginx:rw,noexec,nosuid,size=16m",
            "--tmpfs", "/var/run:rw,noexec,nosuid,size=4m",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=8m",
            "--mount", f"type=bind,source={mount_source},target=/usr/share/nginx/html,readonly",
            IMAGE,
        ],
        timeout=90,
    )

    mapping = _docker(["port", name, "80/tcp"], timeout=15)
    first = mapping.splitlines()[0].strip() if mapping else ""
    _, separator, port = first.rpartition(":")
    if not separator or not port.isdigit():
        _docker(["rm", "-f", name], timeout=20)
        raise PreviewError(f"Docker started the preview but did not return a usable port: {mapping}")

    return {
        "preview_url": f"http://127.0.0.1:{port}",
        "container_name": name,
        "status": "running",
    }


def stop_preview(project_id: str) -> None:
    name = _container_name(project_id)
    subprocess.run(
        ["docker", "rm", "-f", name],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
        shell=False,
    )
