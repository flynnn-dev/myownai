"""Stage 2 Desktop Vision API endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from services import provider_manager
from vision import image_processor, screen_context, screenshot_analyzer, visual_memory

router = APIRouter(prefix="/api/vision", tags=["vision"])


class VisionAnalyzeRequest(BaseModel):
    prompt: str | None = Field(default=None, max_length=1000)
    use_ai: bool = True
    max_width: int | None = Field(default=None, ge=320, le=3840)


@router.get("/screenshot")
async def vision_screenshot(
    max_width: int | None = Query(default=None, ge=320, le=3840),
    quality: int = Query(default=75, ge=30, le=95),
    include_elements: bool = True,
):
    try:
        ctx = await run_in_threadpool(
            screen_context.capture_context,
            include_image=True,
            max_width=max_width,
            quality=quality,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Vision capture failed: {exc}") from exc
    if not include_elements:
        ctx["elements"] = []
    return ctx


@router.post("/analyze")
async def vision_analyze(req: VisionAnalyzeRequest):
    try:
        if req.max_width:
            # Capture at requested width if specified
            _ = image_processor.capture_for_ai(max_width=req.max_width)
        result = await screenshot_analyzer.analyze_screen(
            provider_manager if req.use_ai else None,
            prompt=req.prompt,
            use_ai=req.use_ai,
            source="vision",
        )
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Vision analysis failed: {exc}") from exc


@router.get("/observations")
async def vision_observations(task_id: int | None = Query(default=None, ge=1), limit: int = Query(20, ge=1, le=100)):
    return {"observations": visual_memory.list_observations(task_id=task_id, limit=limit)}


@router.get("/observations/{obs_id}")
async def vision_observation_detail(obs_id: int):
    obs = visual_memory.get_observation(obs_id)
    if not obs:
        raise HTTPException(status_code=404, detail=f"Observation #{obs_id} not found.")
    return obs
