from fastapi import APIRouter, HTTPException

from backend.project_builder.catalog import STACKS
from backend.project_builder.schemas import WebsitePlanRequest, WebsitePlanResponse
from backend.project_builder.planner import create_website_plan
from backend.project_builder.ai_planner import create_ai_blueprint, WebsiteBlueprint
from backend.project_builder.generator_router import router as generator_router

router = APIRouter(
    prefix="/website-builder",
    tags=["AI Website Builder"]
)


@router.get("/stacks")
async def get_supported_stacks():
    return {"status": "success", "stacks": STACKS}


@router.post("/plan", response_model=WebsitePlanResponse)
async def generate_website_plan(request: WebsitePlanRequest):
    try:
        return create_website_plan(request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to create website plan."
        ) from exc


@router.post("/ai-plan", response_model=WebsiteBlueprint)
async def generate_ai_website_plan(request: WebsitePlanRequest):
    try:
        return await create_ai_blueprint(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to generate AI website blueprint."
        ) from exc


# Additive: authenticated project generation and project-library routes.
router.include_router(generator_router)
