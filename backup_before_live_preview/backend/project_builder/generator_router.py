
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
)

from backend.project_builder.project_repository import (
    create_project,
    get_user_project,
    list_user_projects,
    update_project_metadata,
)

router = APIRouter()
logger = logging.getLogger(__name__)

class GenerateProjectRequest(BaseModel):
    blueprint: WebsiteBlueprint
    additional_instructions: str = Field(
        default="",
        max_length=12000,
    )


class SaveProjectFileRequest(BaseModel):
    filename: str = Field(
        min_length=1,
        max_length=240,
    )
    content: str = Field(
        max_length=2_000_000,
    )


class EditProjectFileRequest(BaseModel):
    filename: str = Field(
        min_length=1,
        max_length=240,
    )
    instruction: str = Field(
        min_length=3,
        max_length=12000,
    )
def _user_id(user: dict) -> str:
    value = user.get("id")

    if not value:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user ID is missing.",
        )

    return str(value)

async def _generate_project_with_provider(
    blueprint: dict,
    additional_instructions: str,
) -> dict:

    provider = os.getenv(
        "WEBSITE_GENERATOR_PROVIDER",
        "v0",
    ).strip().lower()
    if provider == "v0":

        try:
            logger.info("Starting website generation using v0.")

            result = await generate_with_v0(
                blueprint=blueprint,
                additional_instructions=additional_instructions,
            )

            generated_files = result.get("files")

            if not isinstance(generated_files, dict) or not generated_files:

                raise HTTPException(
                    status_code=502,
                    detail="v0 returned an empty project.",
                )

            validation = validate_generated_files(
                generated_files
            )

            if not validation.get("valid"):

                logger.error(
                    "v0 generated invalid files: %s",
                    validation.get("errors", []),
                )

                raise HTTPException(
                    status_code=502,
                    detail={
                        "message": (
                            "v0 generated files, but validation failed."
                        ),
                        "validation": validation,
                    },
                )

            result["provider"] = "v0"

            logger.info(
                "Website successfully generated using v0."
            )

            return result

        except V0APIError as exc:

            logger.exception(
                "V0 WEBSITE GENERATION FAILED"
            )

            raise HTTPException(
                status_code=502,
                detail=f"v0 API failed: {str(exc)}",
            ) from exc
    elif provider == "qwen3":

        logger.info(
            "Starting website generation using Qwen3."
        )

        result = await generate_project_files(
            blueprint,
            additional_instructions,
        )

        if not isinstance(result, dict):
            raise RuntimeError(
                "Qwen3 returned an invalid generation response."
            )

        result["provider"] = "qwen3"

        return result

    else:

        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported website generator: {provider}. "
                "Choose 'v0' or 'qwen3' in your .env file."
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
        )

        generated_files = result.get("files")

        if not isinstance(generated_files, dict) or not generated_files:

            raise RuntimeError(
                "The generator returned no source files."
            )

        validation = validate_generated_files(
            generated_files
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

        # Save project metadata.
        document = {
            "project_id": project_id,
            "user_id": user_id,

            "project_name": request.blueprint.project_name,
            "summary": request.blueprint.summary,

            "blueprint": request.blueprint.model_dump(),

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

                "status": document["status"],

                "version": 1,

                "file_count": len(written_files),

                "provider": document["provider"],

                "model": document["model"],

                "v0_chat_id": document["v0_chat_id"],

                "files": source_files,

                "source_files": source_files,

                "validation": validation,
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
