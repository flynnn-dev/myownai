"""Stage 6 Multimodal Perception API endpoints (validated uploads + explicit cloud disclosure)."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from intelligence.resource_manager import resource_cleaner
from memory.settings import settings_store
from multimodal.audio_perception import audio_perception
from multimodal.document_perception import document_perception
from multimodal.image_perception import image_perception
from multimodal.memory_manager import multimodal_memory
from multimodal.video_perception import video_perception
from multimodal.visual_context import visual_context_extractor
from services import provider_manager

router = APIRouter(prefix="/api/multimodal", tags=["multimodal"])


class AnalyzeAssetReq(BaseModel):
    asset_id: str = Field(min_length=3, max_length=64)
    prompt: str | None = Field(default=None, max_length=2000)
    task: str = Field(default="describe", max_length=40)
    disclosure_acknowledged: bool = False
    use_ai: bool = True
    project_id: int | None = Field(default=None, ge=1)
    language: str | None = None


class CompareAssetsReq(BaseModel):
    asset_id_a: str = Field(min_length=3, max_length=64)
    asset_id_b: str = Field(min_length=3, max_length=64)
    prompt: str | None = Field(default=None, max_length=2000)
    disclosure_acknowledged: bool = False
    use_ai: bool = True


@router.post("/upload")
async def upload_asset(
    file: UploadFile = File(...),
    kind: Literal["image", "document", "audio", "video"] | None = Form(default=None),
):
    data = await file.read()
    try:
        asset = multimodal_memory.save_upload(
            file.filename or "upload",
            data,
            content_type=file.content_type,
            explicit_kind=kind,
        )
        return {"asset": asset, "cloud_disclosure": asset.get("cloud_disclosure")}
    except OverflowError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/assets")
async def list_assets(kind: str | None = Query(default=None), limit: int = Query(50, ge=1, le=200)):
    return {"assets": multimodal_memory.list_assets(kind=kind, limit=limit)}


@router.post("/analyze")
async def analyze_asset(req: AnalyzeAssetReq):
    asset = multimodal_memory.get_asset(req.asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail=f"Asset '{req.asset_id}' not found.")
    settings = settings_store.get_settings()
    need_disclosure = bool(settings.get("cloud_upload_disclosure_required", True))
    if req.use_ai and need_disclosure and not req.disclosure_acknowledged:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Explicit confirmation required before sending private content to the cloud AI model.",
                "cloud_disclosure": asset.get("cloud_disclosure"),
            },
        )
    mgr = provider_manager if req.use_ai else None
    async with resource_cleaner.multimodal_semaphore:
        try:
            kind = asset["kind"]
            if kind == "image":
                result = await image_perception.analyze(mgr, asset, prompt=req.prompt, task=req.task)
            elif kind == "document":
                result = await document_perception.analyze(mgr, asset, prompt=req.prompt, task=req.task or "summarize")
            elif kind == "audio":
                result = await audio_perception.analyze(mgr, asset, prompt=req.prompt, language=req.language)
            elif kind == "video":
                result = await video_perception.analyze(mgr, asset, prompt=req.prompt)
            else:
                raise HTTPException(status_code=422, detail=f"Unsupported asset kind '{kind}'.")
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Multimodal analysis failed: {exc}") from exc

    if req.project_id:
        result["project_link"] = visual_context_extractor.link_to_project(result, project_id=req.project_id)
    updated = multimodal_memory.record_analysis(req.asset_id, result, disclosed_to_cloud=bool(req.use_ai and req.disclosure_acknowledged))
    return {"asset": updated, "analysis": result}


@router.post("/compare")
async def compare_assets(req: CompareAssetsReq):
    a = multimodal_memory.get_asset(req.asset_id_a)
    b = multimodal_memory.get_asset(req.asset_id_b)
    if not a or not b:
        raise HTTPException(status_code=404, detail="One or both assets were not found.")
    if a["kind"] != b["kind"]:
        raise HTTPException(status_code=422, detail="Assets to compare must have the same kind (both images or both documents).")
    settings = settings_store.get_settings()
    if req.use_ai and bool(settings.get("cloud_upload_disclosure_required", True)) and not req.disclosure_acknowledged:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Explicit confirmation required before sending assets to the cloud AI model.",
                "cloud_disclosure": {"asset_a": a.get("cloud_disclosure"), "asset_b": b.get("cloud_disclosure")},
            },
        )
    mgr = provider_manager if req.use_ai else None
    async with resource_cleaner.multimodal_semaphore:
        if a["kind"] == "image":
            res = await image_perception.compare(mgr, a, b, prompt=req.prompt)
        elif a["kind"] == "document":
            res = await document_perception.compare(mgr, a, b, prompt=req.prompt)
        else:
            raise HTTPException(status_code=422, detail=f"Comparison is supported for images and documents (got '{a['kind']}').")
    return {"comparison": res}


@router.delete("/assets/{asset_uid}")
async def delete_asset(asset_uid: str):
    if not multimodal_memory.delete_asset(asset_uid):
        raise HTTPException(status_code=404, detail=f"Asset '{asset_uid}' not found.")
    return {"deleted": True, "asset_uid": asset_uid}


@router.post("/cleanup")
async def cleanup_assets():
    return resource_cleaner.cleanup_all()
