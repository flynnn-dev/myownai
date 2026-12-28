"""Stage 3 Web Research, Multi-Source Comparison & Cited Report API."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from database import db
from memory.conversation import conversations
from research import report_generator, search_engine
from research.research_manager import research_manager
from services import provider_manager

router = APIRouter(prefix="/api/research", tags=["research"])


class ResearchStartRequest(BaseModel):
    objective: str = Field(min_length=2, max_length=2000)
    urls: list[str] | None = None
    conversation_id: int | None = Field(default=None, ge=1)
    max_sources: int = Field(default=5, ge=1, le=10)
    background: bool = True
    use_browser: bool = True


class CompareRequest(BaseModel):
    objective: str = Field(min_length=2, max_length=2000)
    subjects: list[str] | None = None
    criteria: list[str] | None = None
    urls: list[str] | None = None
    max_sources: int = Field(default=6, ge=1, le=10)
    background: bool = False
    use_browser: bool = True


class ReportExportRequest(BaseModel):
    task_id: int = Field(ge=1)
    format: Literal["markdown", "html", "pdf"] = "markdown"


def _task_or_404(task_id: int) -> dict:
    task = research_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Research task #{task_id} not found.")
    return task


@router.get("/providers")
async def research_providers():
    return {"providers": search_engine.available_providers()}


@router.post("/start")
async def research_start(req: ResearchStartRequest):
    conv_id = conversations.ensure(req.conversation_id) if req.conversation_id else None
    return await research_manager.start_research(
        provider_manager,
        objective=req.objective.strip(),
        mode="research",
        urls=req.urls,
        conversation_id=conv_id,
        max_sources=req.max_sources,
        background=req.background,
        use_browser=req.use_browser,
    )


@router.post("/compare")
async def research_compare(req: CompareRequest):
    return await research_manager.start_research(
        provider_manager,
        objective=req.objective.strip(),
        mode="compare",
        subjects=req.subjects,
        criteria=req.criteria,
        urls=req.urls,
        max_sources=req.max_sources,
        background=req.background,
        use_browser=req.use_browser,
    )


@router.get("/tasks")
async def research_list_tasks(limit: int = Query(25, ge=1, le=100)):
    return {"tasks": research_manager.list_tasks(limit=limit)}


@router.get("/tasks/{task_id}")
async def research_get_task(task_id: int):
    return _task_or_404(task_id)


@router.post("/tasks/{task_id}/cancel")
async def research_cancel_task(task_id: int):
    try:
        return research_manager.cancel_task(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/tasks/{task_id}/sources")
async def research_task_sources(task_id: int):
    _task_or_404(task_id)
    return {"sources": research_manager.get_sources(task_id)}


@router.get("/reports")
async def research_reports(limit: int = Query(30, ge=1, le=100)):
    return {"reports": report_generator.list_reports(limit=limit)}


@router.get("/reports/{report_id}/download")
async def research_report_download(report_id: int):
    row = db.query_one("SELECT * FROM research_reports WHERE id=?", (report_id,))
    if not row or not row.get("file_path"):
        raise HTTPException(status_code=404, detail=f"Report #{report_id} not found.")
    from pathlib import Path
    path = Path(row["file_path"])
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Exported report file no longer exists on disk.")
    return FileResponse(path, filename=path.name)


@router.post("/reports/export")
async def research_export_report(req: ReportExportRequest):
    task = _task_or_404(req.task_id)
    sources = task.get("sources") or []
    try:
        return report_generator.export_report(task, sources, fmt=req.format)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
