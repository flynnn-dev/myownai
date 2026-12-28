"""Stage 6 Screen Intelligence API endpoints."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from memory.settings import settings_store
from screen.capture_manager import screen_capture_manager
from screen.context_analyzer import screen_context_analyzer
from screen.window_service import window_service
from services import provider_manager

router = APIRouter(prefix="/api/screen", tags=["screen"])


class ScreenCaptureReq(BaseModel):
    mode: Literal["desktop", "window", "region"] = "desktop"
    hwnd: int | None = None
    window_query: str | None = Field(default=None, max_length=120)
    region: dict[str, int] | None = None
    max_width: int = Field(default=1280, ge=320, le=3840)
    quality: int = Field(default=76, ge=30, le=95)


class ScreenAnalyzeReq(BaseModel):
    capture_id: str | None = None
    mode: Literal["desktop", "window", "region"] = "desktop"
    hwnd: int | None = None
    window_query: str | None = Field(default=None, max_length=120)
    region: dict[str, int] | None = None
    prompt: str | None = Field(default=None, max_length=1500)
    use_ai: bool = True
    include_ocr: bool = True
    disclosure_acknowledged: bool = False


@router.get("/status")
async def screen_status():
    return screen_capture_manager.status()


@router.get("/windows")
async def list_windows():
    return {"windows": await run_in_threadpool(window_service.list_windows)}


@router.post("/capture")
async def capture_screen(req: ScreenCaptureReq):
    try:
        cap = await run_in_threadpool(
            screen_capture_manager.capture,
            mode=req.mode,
            hwnd=req.hwnd,
            window_query=req.window_query,
            region=req.region,
            max_width=req.max_width,
            quality=req.quality,
        )
        return cap
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Screen capture failed: {exc}") from exc


@router.post("/analyze")
async def analyze_screen(req: ScreenAnalyzeReq):
    settings = settings_store.get_settings()
    if req.use_ai and bool(settings.get("cloud_upload_disclosure_required", True)) and not req.disclosure_acknowledged:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Explicit confirmation required before sending the captured screenshot to the cloud AI model.",
                "data_sent": "Resized captured screenshot (JPEG) and UI Automation element labels.",
            },
        )
    try:
        return await screen_context_analyzer.analyze(
            provider_manager if req.use_ai else None,
            capture_id=req.capture_id,
            mode=req.mode,
            hwnd=req.hwnd,
            window_query=req.window_query,
            region=req.region,
            prompt=req.prompt,
            use_ai=req.use_ai,
            include_ocr=req.include_ocr,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Screen analysis failed: {exc}") from exc


@router.post("/stop-sharing")
async def stop_sharing():
    return screen_capture_manager.stop_sharing()
