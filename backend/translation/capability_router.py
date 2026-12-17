"""Read-only endpoints for translation route and quality readiness."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from backend.translation.capability_reporting import (
    build_capability_catalog,
    get_translation_pair_report,
    load_quality_approvals,
)

router = APIRouter(prefix="/api/v1/translation/capabilities", tags=["Translation Capabilities"])


@router.get("")
async def list_translation_capabilities():
    """List central registry entries and explain that configuration is not validation."""
    try:
        return build_capability_catalog(load_quality_approvals())
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=500, detail="Unable to load translation quality approvals.") from exc


@router.get("/{source_language}/{target_language}")
async def get_translation_capability(
    source_language: str,
    target_language: str,
    minimum_reviewed_examples: int = Query(default=30, ge=1, le=10000),
):
    """Check one directional language pair and its explicit review evidence."""
    try:
        return get_translation_pair_report(
            source_language,
            target_language,
            load_quality_approvals(),
            minimum_reviewed_examples=minimum_reviewed_examples,
        )
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=500, detail="Unable to load translation quality approvals.") from exc
