
"""Authenticated API endpoints for generating and managing user projects."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import time
from datetime import datetime, timezone
from uuid import uuid4
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from backend.auth.auth_routes import get_current_user
from backend.project_builder.ai_planner import WebsiteBlueprint
from backend.project_builder.code_generator import (
    CodeGenerationError,
    generate_project_files,
    revise_source_file,
)
from backend.project_builder.code_validator import validate_generated_files
from backend.project_builder.code_repair import repair_invalid_generated_files
from backend.project_builder.project_quality import validate_project_completeness
from backend.project_builder.generation_quality import audit_generation_coverage
from backend.project_builder.website_functional_audit import audit_generated_project
from backend.project_builder.standalone_html_generator import (
    GroqRateLimitError,
    StandaloneHTMLGenerationError,
    generate_standalone_html,
)
from backend.project_builder.v0_client import (
    V0APIError,
    generate_with_v0,
)
from backend.project_builder.project_manager import (
    ProjectStorageError,
    list_project_files,
    read_project_file,
    write_project_files,
    update_project_file,
    list_file_versions,
    read_project_file_version,
    restore_project_file_version,
    duplicate_project_directory,
    delete_project_directory,
)
from backend.project_builder.preview_manager import (
    PreviewError,
    start_static_preview,
    stop_preview,
)
from backend.project_builder.project_repository import (
    create_project,
    get_user_project,
    list_user_projects,
    update_project_metadata,
    delete_user_project,
)
router = APIRouter()
logger = logging.getLogger(__name__)
class GenerateProjectRequest(BaseModel):
    blueprint: WebsiteBlueprint
    additional_instructions: str = Field(
        default="",
        max_length=12000,
    )
    output_format: Literal["single_html", "multi_file"] | None = None


class SaveProjectFileRequest(BaseModel):
    filename: str = Field(
        min_length=1,
        max_length=240,
    )
    content: str = Field(
        max_length=2_000_000,
    )


class EditProjectFileRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=240)
    instruction: str = Field(min_length=3, max_length=12000)


class RenameProjectRequest(BaseModel):
    project_name: str = Field(min_length=1, max_length=120)


class RestoreProjectFileRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=240)
    version_id: str = Field(min_length=1, max_length=64)
def _user_id(user: dict) -> str:
    value = user.get("id")

    if not value:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user ID is missing.",
        )

    return str(value)



def _should_attempt_ai_repair(result: dict) -> bool:
    """Keep Groq standalone generation one-shot; retain existing repair for other providers."""
    provider = str((result or {}).get("provider") or "").strip().lower()
    return provider not in {"groq_standalone", "groq", "standalone_html"}


def _resolved_output_format(result: dict, request: GenerateProjectRequest) -> str:
    """Resolve the actual generated format, preserving legacy request defaults."""
    value = result.get("output_format")
    if value in {"single_html", "multi_file"}:
        return value

    if request.output_format in {"single_html", "multi_file"}:
        return request.output_format

    return "single_html" if request.blueprint.builder_mode == "quick" else "multi_file"
async def _generate_project_with_provider(
    blueprint: dict,
    additional_instructions: str,
    output_format: str | None = None,
) -> dict:
    """Route a project to a single-file HTML or multi-file generation provider.

    Quick Website is always a standalone index.html. Business Website defaults
    to multi-file for older API clients, but the UI can explicitly request
    single_html. Full-Stack Application always remains multi-file.
    """
    builder_mode = str(blueprint.get("builder_mode", "quick")).strip().lower()

    if builder_mode not in {"quick", "business", "fullstack"}:
        raise HTTPException(status_code=422, detail=f"Unsupported builder mode: {builder_mode}")

    if builder_mode == "quick":
        resolved_format = "single_html"
    elif output_format is None:
        # Backward compatibility for existing clients that do not send this field.
        resolved_format = "multi_file"
    else:
        resolved_format = str(output_format).strip().lower()

    if resolved_format not in {"single_html", "multi_file"}:
        raise HTTPException(
            status_code=422,
            detail="output_format must be either 'single_html' or 'multi_file'.",
        )

    if builder_mode == "fullstack" and resolved_format == "single_html":
        raise HTTPException(
            status_code=422,
            detail="Full-Stack Application requires multi_file output. Choose Business Website for a single index.html frontend.",
        )

    if builder_mode == "quick" and resolved_format != "single_html":
        raise HTTPException(
            status_code=422,
            detail="Quick Website always produces one self-contained index.html file.",
        )

    if resolved_format == "single_html":
        provider = os.getenv(
            "WEBSITE_SINGLE_FILE_PROVIDER",
            os.getenv(
                "WEBSITE_QUICK_PROVIDER",
                os.getenv("WEBSITE_GENERATOR_PROVIDER", "groq_standalone"),
            ),
        ).strip().lower()

        if provider in {"groq_standalone", "standalone_html", "groq"}:
            try:
                logger.info(
                    "Starting %s generation as a single index.html using Groq standalone HTML.",
                    builder_mode,
                )
                result = await generate_standalone_html(
                    blueprint=blueprint,
                    additional_instructions=additional_instructions,
                )
                generated_files = result.get("files")
                if not isinstance(generated_files, dict) or set(generated_files) != {"index.html"}:
                    raise HTTPException(
                        status_code=502,
                        detail="Single-file generation must return exactly index.html.",
                    )
                result["provider"] = "groq_standalone"
                result["single_file"] = True
                result["output_format"] = "single_html"
                return result
            except GroqRateLimitError as exc:
                logger.warning(
                    "GROQ WEBSITE GENERATION RATE-LIMITED | stage=%s | partial_chars=%d | retry_after=%s",
                    exc.stage, len(exc.partial_html or ""), exc.retry_after_seconds,
                )
                raise HTTPException(
                    status_code=429,
                    detail={
                        "message": str(exc),
                        "stage": exc.stage,
                        "retry_after_seconds": exc.retry_after_seconds,
                        "partial_html": exc.partial_html or None,
                        "partial_html_chars": len(exc.partial_html or ""),
                        "recoverable": bool(exc.partial_html),
                    },
                ) from exc
            except StandaloneHTMLGenerationError as exc:
                logger.exception("GROQ SINGLE-FILE WEBSITE GENERATION FAILED")
                if exc.partial_html:
                    raise HTTPException(
                        status_code=503,
                        detail={
                            "message": f"Standalone HTML generation stopped before completion: {exc}",
                            "stage": exc.stage,
                            "partial_html": exc.partial_html,
                            "partial_html_chars": len(exc.partial_html),
                            "recoverable": True,
                        },
                    ) from exc
                raise HTTPException(
                    status_code=502,
                    detail=f"Standalone HTML generation failed: {exc}",
                ) from exc
        if provider != "v0":
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Unsupported single-file provider '{provider}'. "
                    "Set WEBSITE_SINGLE_FILE_PROVIDER=groq_standalone and configure GROQ_API_KEY."
                ),
            )
    else:
        provider = os.getenv("WEBSITE_FULLSTACK_PROVIDER", "v0").strip().lower()

    if provider == "v0":
        try:
            logger.info(
                "Starting %s generation using v0 (output_format=%s).",
                builder_mode,
                resolved_format,
            )
            result = await generate_with_v0(
                blueprint=blueprint,
                additional_instructions=additional_instructions,
            )
            generated_files = result.get("files")
            if not isinstance(generated_files, dict) or not generated_files:
                raise HTTPException(status_code=502, detail="v0 returned an empty project.")

            normalized_paths = {str(path).replace("\\", "/").lower() for path in generated_files}
            if resolved_format == "single_html":
                if len(generated_files) != 1 or normalized_paths != {"index.html"}:
                    raise HTTPException(
                        status_code=502,
                        detail="Single-file output was requested, but v0 did not return exactly one index.html file. Use the Groq standalone provider.",
                    )
                result["single_file"] = True
                result["output_format"] = "single_html"
            else:
                if len(generated_files) < 2:
                    raise HTTPException(
                        status_code=502,
                        detail="Business and Full-Stack multi-file projects require at least two source files.",
                    )
                result["single_file"] = False
                result["output_format"] = "multi_file"

            validation = validate_generated_files(generated_files)
            repair_report = {
                "attempted": [],
                "repaired": [],
                "failures": [],
                "scope": "syntax_error_repair_only",
            }
            if not validation.get("valid"):
                generated_files, repair_report = await repair_invalid_generated_files(
                    generated_files,
                    validation,
                    revise_source_file,
                )
                validation = validate_generated_files(generated_files)
            if not validation.get("valid"):
                raise HTTPException(
                    status_code=502,
                    detail={
                        "message": "v0 generated files did not pass validation after the bounded repair attempt.",
                        "validation": validation,
                        "repair": repair_report,
                    },
                )
            result["provider"] = "v0"
            result["validation"] = validation
            result["repair"] = repair_report
            result["files"] = generated_files
            return result
        except V0APIError as exc:
            logger.exception("V0 WEBSITE GENERATION FAILED")
            raise HTTPException(status_code=502, detail=f"v0 API failed: {str(exc)}") from exc

    if provider == "qwen3":
        if resolved_format == "single_html":
            raise HTTPException(
                status_code=400,
                detail="Qwen3 currently generates multi-file projects. Use Groq standalone for a single index.html.",
            )
        try:
            result = await generate_project_files(blueprint, additional_instructions)
        except CodeGenerationError as exc:
            raise HTTPException(status_code=503, detail=f"Qwen3 multi-file generation failed: {exc}") from exc
        if not isinstance(result, dict) or not isinstance(result.get("files"), dict):
            raise HTTPException(status_code=502, detail="Qwen3 returned an invalid project response.")
        if len(result["files"]) < 2:
            raise HTTPException(status_code=502, detail="The selected mode requires a multi-file project.")
        result["provider"] = "qwen3"
        result["single_file"] = False
        result["output_format"] = "multi_file"
        return result

    raise HTTPException(
        status_code=400,
        detail=(
            f"Unsupported provider '{provider}' for output format '{resolved_format}'. "
            "Single-file output supports groq_standalone (or v0 when it returns only index.html); "
            "multi-file output supports v0 or qwen3."
        ),
    )

@router.post("/projects/generate")
async def generate_and_save_project(
    request: GenerateProjectRequest,
    user: dict = Depends(get_current_user),
):

    user_id = _user_id(user)

    project_id = str(uuid4())

    now = datetime.now(timezone.utc)

    try:

        result = await _generate_project_with_provider(
            request.blueprint.model_dump(),
            request.additional_instructions,
            request.output_format,
        )

        generated_files = result.get("files")

        if not isinstance(generated_files, dict) or not generated_files:

            raise RuntimeError(
                "The generator returned no source files."
            )

        validation = validate_generated_files(
            generated_files
        )
        repair_report = result.get("repair") or {
            "attempted": [],
            "repaired": [],
            "failures": [],
            "scope": "syntax_error_repair_only",
        }
        if not validation.get("valid") and _should_attempt_ai_repair(result):
            generated_files, route_repair_report = await repair_invalid_generated_files(
                generated_files,
                validation,
                revise_source_file,
            )
            repair_report = route_repair_report
            validation = validate_generated_files(generated_files)
        elif not validation.get("valid"):
            # Groq standalone HTML is deliberately one-shot. Never spend another
            # model call repairing its output; return the validation diagnostics.
            repair_report = {
                "attempted": [],
                "repaired": [],
                "failures": [],
                "scope": "disabled_for_one_shot_groq",
            }
        result["files"] = generated_files

        resolved_output_format = _resolved_output_format(result, request)
        quality = validate_project_completeness(
            generated_files,
            resolved_output_format,
        )

        validation.setdefault("warnings", [])
        validation.setdefault("errors", [])
        validation["warnings"].extend(quality.get("warnings", []))
        validation["errors"].extend(quality.get("errors", []))
        validation["valid"] = not validation["errors"]

        # Diagnostic-only feature coverage signals; never block saving based on text matches.
        generation_quality = audit_generation_coverage(
            request.blueprint.model_dump(),
            generated_files,
        )

        # Static functional-readiness audit. Diagnostic only; never blocks saving.
        functional_audit = audit_generated_project(
            generated_files,
            resolved_output_format,
        )

        if not validation.get("valid"):

            raise HTTPException(
                status_code=422,
                detail={
                    "message": (
                        "Generated files did not pass validation."
                    ),
                    "validation": validation,
                },
            )

        # Save generated files.
        written_files = write_project_files(
            project_id,
            generated_files,
        )

        # Save project metadata. A single-file frontend deliberately does not
        # claim that framework, backend or database source code was generated.
        is_single_file = bool(result.get("single_file", resolved_output_format == "single_html"))
        document = {
            "project_id": project_id,
            "user_id": user_id,

            "project_name": request.blueprint.project_name,
            "summary": request.blueprint.summary,
            "builder_mode": request.blueprint.builder_mode,
            "output_format": resolved_output_format,
            "single_file": is_single_file,
            "frontend": "HTML/CSS/JavaScript (index.html)" if is_single_file else request.blueprint.frontend,
            "backend": "Not included — frontend only" if is_single_file else request.blueprint.backend,
            "database": "Not included — frontend only" if is_single_file else request.blueprint.database,

            "blueprint": request.blueprint.model_dump(),
            "generation_quality": generation_quality,
            "functional_audit": functional_audit,
            "code_repair": repair_report,

            "storage_key": project_id,

            "files": written_files,
            "file_count": len(written_files),

            "total_characters": result.get(
                "total_characters",
                0,
            ),

            "model": result.get(
                "model",
                "local",
            ),

            "provider": result.get(
                "provider",
                "unknown",
            ),

            "v0_chat_id": result.get(
                "v0_chat_id"
            ),

            "status": "generated",
            "version": 1,

            "created_at": now,
            "updated_at": now,
        }

        await create_project(document)

        # Return source code to the frontend editor.
        source_files = {
            path: read_project_file(
                project_id,
                path,
            )
            for path in written_files
        }

        return {
            "status": "success",

            "project": {
                "project_id": project_id,

                "project_name": document["project_name"],

                "summary": document["summary"],
                "builder_mode": document["builder_mode"],
                "output_format": document["output_format"],
                "single_file": document["single_file"],
                "frontend": document["frontend"],
                "backend": document["backend"],
                "database": document["database"],

                "status": document["status"],

                "version": 1,

                "file_count": len(written_files),

                "provider": document["provider"],

                "model": document["model"],

                "v0_chat_id": document["v0_chat_id"],

                "files": source_files,

                "source_files": source_files,

                "validation": validation,
                "generation_quality": generation_quality,
                "functional_audit": functional_audit,
                "code_repair": repair_report,
            },
        }

    except HTTPException:
        raise

    except ProjectStorageError as exc:

        logger.exception("Project storage failed.")

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except RuntimeError as exc:

        logger.exception("Project generation failed.")

        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except Exception as exc:

        logger.exception(
            "Unexpected project generation error."
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Project generation failed: "
                f"{type(exc).__name__}"
            ),
        ) from exc
@router.get("/projects")
async def get_my_projects(
    user: dict = Depends(get_current_user),
):

    try:

        projects = await list_user_projects(
            _user_id(user)
        )

        return {
            "projects": projects,
            "count": len(projects),
        }

    except RuntimeError as exc:

        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc
@router.get("/projects/{project_id}")
async def get_my_project(
    project_id: str,
    user: dict = Depends(get_current_user),
):

    try:

        project = await get_user_project(
            project_id,
            _user_id(user),
        )

        if project is None:

            raise HTTPException(
                status_code=404,
                detail="Project not found.",
            )

        paths = list_project_files(
            project_id
        )

        source_files = {
            path: read_project_file(
                project_id,
                path,
            )
            for path in paths
        }

        project["source_files"] = source_files
        project["files"] = source_files

        return {
            "project": project
        }

    except HTTPException:
        raise

    except RuntimeError as exc:

        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except ProjectStorageError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc
async def _require_owned_project(
    project_id: str,
    user_id: str,
):

    project = await get_user_project(
        project_id,
        user_id,
    )

    if project is None:

        raise HTTPException(
            status_code=404,
            detail="Project not found.",
        )

    return project


@router.patch("/projects/{project_id}")
async def rename_user_project(
    project_id: str, request: RenameProjectRequest, user: dict = Depends(get_current_user),
):
    user_id = _user_id(user)
    await _require_owned_project(project_id, user_id)
    name = request.project_name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Project name cannot be empty.")
    updated = await update_project_metadata(project_id, user_id, {"project_name": name})
    if not updated:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"status": "success", "project_id": project_id, "project_name": name}


@router.post("/projects/{project_id}/duplicate")
async def duplicate_user_project(project_id: str, user: dict = Depends(get_current_user)):
    user_id = _user_id(user)
    source = await _require_owned_project(project_id, user_id)
    new_id = str(uuid4())
    try:
        duplicate_project_directory(project_id, new_id)
        copied = dict(source)
        copied.pop("_id", None)
        copied.update({
            "project_id": new_id,
            "project_name": f"{str(source.get('project_name') or 'Untitled project')[:108]} (Copy)",
            "status": "duplicated",
            "version": 1,
            # A duplicate owns independent source files; do not bind it to the
            # original provider-hosted preview workspace.
            "v0_chat_id": None,
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        })
        await create_project(copied)
        return {"status": "success", "project": {"project_id": new_id, "project_name": copied["project_name"]}}
    except Exception:
        try:
            delete_project_directory(new_id)
        except Exception:
            logger.exception("Could not clean up failed duplicate project storage.")
        raise


@router.delete("/projects/{project_id}")
async def delete_user_project_route(
    project_id: str, confirm: bool = False, user: dict = Depends(get_current_user),
):
    if not confirm:
        raise HTTPException(status_code=400, detail="Pass confirm=true to permanently delete this project.")
    user_id = _user_id(user)
    await _require_owned_project(project_id, user_id)
    try:
        delete_project_directory(project_id)
        deleted = await delete_user_project(project_id, user_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Project not found.")
        return {"status": "success", "project_id": project_id, "message": "Project permanently deleted."}
    except ProjectStorageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/projects/{project_id}/functional-audit")
async def run_project_functional_audit(
    project_id: str,
    user: dict = Depends(get_current_user),
):
    """Re-run the diagnostic source audit on the currently saved project files."""
    project = await _require_owned_project(project_id, _user_id(user))
    try:
        paths = list_project_files(project_id)
        source_files = {
            path: read_project_file(project_id, path)
            for path in paths
        }
        output_format = project.get("output_format") or (
            "single_html" if project.get("single_file") else "multi_file"
        )
        audit = audit_generated_project(source_files, output_format)
        return {"status": "success", "project_id": project_id, "functional_audit": audit}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ProjectStorageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/projects/{project_id}/files")
async def save_project_source_file(
    project_id: str,
    request: SaveProjectFileRequest,
    user: dict = Depends(get_current_user),
):

    user_id = _user_id(user)

    try:

        await _require_owned_project(
            project_id,
            user_id,
        )

        update_project_file(
            project_id,
            request.filename,
            request.content,
        )

        paths = list_project_files(
            project_id
        )

        await update_project_metadata(
            project_id,
            user_id,
            {
                "files": paths,
                "file_count": len(paths),
                "status": "edited",
            },
        )

        return {
            "status": "success",
            "filename": request.filename,
        }

    except HTTPException:
        raise

    except FileNotFoundError as exc:

        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    except ProjectStorageError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except RuntimeError as exc:

        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc
@router.get("/projects/{project_id}/files/versions")
async def get_project_file_versions(
    project_id: str,
    filename: str,
    user: dict = Depends(get_current_user),
):
    """List saved rollback points for one file owned by the authenticated user."""
    await _require_owned_project(project_id, _user_id(user))
    try:
        # Confirm the requested source file exists before exposing its history.
        read_project_file(project_id, filename)
        versions = list_file_versions(project_id, filename)
        return {
            "status": "success",
            "project_id": project_id,
            "filename": filename,
            "versions": versions,
            "count": len(versions),
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ProjectStorageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/projects/{project_id}/files/restore")
async def restore_project_source_file_version(
    project_id: str,
    request: RestoreProjectFileRequest,
    user: dict = Depends(get_current_user),
):
    """Restore a validated historical source version without losing the current version."""
    user_id = _user_id(user)
    await _require_owned_project(project_id, user_id)
    try:
        restored_content = read_project_file_version(
            project_id, request.filename, request.version_id
        )
        validation = validate_generated_files({request.filename: restored_content})
        if not validation.get("valid"):
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "edited file did not pass validation; the saved source was preserved",
                    "validation": validation,
                },
            )

        restored = restore_project_file_version(
            project_id, request.filename, request.version_id
        )
        paths = list_project_files(project_id)
        await update_project_metadata(
            project_id,
            user_id,
            {"files": paths, "file_count": len(paths), "status": "edited"},
        )
        return {
            "status": "success",
            "project_id": project_id,
            "filename": request.filename,
            "content": restored,
            "validation": validation,
        }
    except HTTPException:
        raise
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ProjectStorageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/projects/{project_id}/edit")
async def ai_edit_project_source_file(
    project_id: str,
    request: EditProjectFileRequest,
    user: dict = Depends(get_current_user),
):

    user_id = _user_id(user)

    try:

        await _require_owned_project(
            project_id,
            user_id,
        )

        original = read_project_file(
            project_id,
            request.filename,
        )

        revised = await revise_source_file(
            request.filename,
            original,
            request.instruction,
        )

        validation = validate_generated_files(
            {
                request.filename: revised
            }
        )

        if not validation.get("valid"):

            raise HTTPException(
                status_code=422,
                detail={
                    "message": (
                        "AI changes failed validation; "
                        "original file was preserved."
                    ),
                    "validation": validation,
                },
            )

        update_project_file(
            project_id,
            request.filename,
            revised,
        )

        paths = list_project_files(
            project_id
        )

        await update_project_metadata(
            project_id,
            user_id,
            {
                "files": paths,
                "file_count": len(paths),
                "status": "edited",
            },
        )

        return {
            "status": "success",
            "filename": request.filename,
            "content": revised,
            "validation": validation,
        }

    except HTTPException:
        raise

    except FileNotFoundError as exc:

        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    except ProjectStorageError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except CodeGenerationError as exc:

        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except RuntimeError as exc:

        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc
def _create_preview_ticket(chat_id: str, user_id: str) -> str:
    """Create a short-lived signed ticket for the isolated preview proxy."""
    secret = os.getenv("WEBSITE_PREVIEW_SIGNING_SECRET", "")
    if len(secret) < 32:
        raise RuntimeError(
            "WEBSITE_PREVIEW_SIGNING_SECRET must be at least 32 characters."
        )

    payload = {
        "chat_id": chat_id,
        "user_id": user_id,
        "exp": int(time.time()) + 600,
    }
    encoded = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ).decode("ascii").rstrip("=")

    signature = hmac.new(
        secret.encode("utf-8"),
        encoded.encode("ascii"),
        hashlib.sha256,
    ).digest()
    signed = base64.urlsafe_b64encode(signature).decode("ascii").rstrip("=")
    return f"{encoded}.{signed}"


@router.get("/projects/{project_id}/preview")
async def get_project_preview(
    project_id: str,
    user: dict = Depends(get_current_user),
):
    """Return a short-lived URL on the isolated preview-only origin."""
    user_id = _user_id(user)

    try:
        project = await get_user_project(project_id, user_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found.")

        chat_id = project.get("v0_chat_id")
        if project.get("provider") != "v0" or not chat_id:
            raise HTTPException(
                status_code=400,
                detail="This project does not have a v0-hosted live preview.",
            )

        proxy_base = os.getenv("PREVIEW_PROXY_BASE_URL", "").rstrip("/")
        if not proxy_base:
            raise HTTPException(
                status_code=503,
                detail="PREVIEW_PROXY_BASE_URL is not configured.",
            )

        ticket = _create_preview_ticket(str(chat_id), user_id)
        preview_url = (
            f"{proxy_base}/api/v0-preview/"
            f"{chat_id}/?ticket={ticket}"
        )
        return {
            "status": "success",
            "preview_url": preview_url,
            "expires_in": 600,
        }

    except HTTPException:
        raise
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
@router.post("/projects/{project_id}/docker-preview")
async def start_project_docker_preview(
    project_id: str,
    user: dict = Depends(get_current_user),
):
    """Start an owner-authorized, resource-limited local Docker preview."""
    await _require_owned_project(project_id, _user_id(user))
    try:
        result = start_static_preview(project_id)
        return {
            "status": "success",
            **result,
            "preview_type": "static-html",
        }
    except PreviewError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/projects/{project_id}/docker-preview/stop")
async def stop_project_docker_preview(
    project_id: str,
    user: dict = Depends(get_current_user),
):
    """Stop the preview container belonging to the authenticated project owner."""
    await _require_owned_project(project_id, _user_id(user))
    stop_preview(project_id)
    return {"status": "success", "message": "Docker preview stopped."}
