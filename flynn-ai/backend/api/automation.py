"""Stage 5 Advanced Automation, Workflows, Scheduler, Files, Apps, Clipboard & Memory API."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from apps import app_manager
from automation import history as auto_history
from automation.executor import automation_executor
from automation.scheduler import task_scheduler
from automation.workflow_manager import workflow_manager
from clipboard_assistant import process_clipboard
from files import file_manager, workspace_guard
from memory import personal_memory
from memory.settings import SettingsUpdate, settings_store
from services import provider_manager

router = APIRouter(prefix="/api", tags=["automation"])


def _http_err(exc: Exception) -> HTTPException:
    if isinstance(exc, PermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, KeyError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, FileNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, FileExistsError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=422, detail=str(exc))
    if isinstance(exc, RuntimeError):
        return HTTPException(status_code=409, detail=str(exc))
    return HTTPException(status_code=500, detail=str(exc))


# ============================================================ Schemas
class CreateAutomationTaskReq(BaseModel):
    instruction: str = Field(min_length=2, max_length=3000)
    conversation_id: int | None = Field(default=None, ge=1)
    steps: list[dict[str, Any]] | None = None


class ApproveAutomationReq(BaseModel):
    approve_high_risk: bool = False
    background: bool = True


class WorkflowReq(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    trigger_type: str = "manual"
    trigger_config: dict[str, Any] = Field(default_factory=dict)
    conditions: list[dict[str, Any]] = Field(default_factory=list)
    steps: list[dict[str, Any]] = Field(default_factory=list)
    enabled: bool = True


class WorkflowUpdateReq(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    trigger_type: str | None = None
    trigger_config: dict[str, Any] | None = None
    conditions: list[dict[str, Any]] | None = None
    steps: list[dict[str, Any]] | None = None
    enabled: bool | None = None


class WorkflowRunReq(BaseModel):
    auto_approve_low: bool = False
    approve_high_risk: bool = False
    background: bool = True


class ScheduleCreateReq(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    schedule_type: Literal["once", "daily", "weekly", "monthly", "custom_interval"] = "daily"
    schedule_config: dict[str, Any] = Field(default_factory=dict)
    timezone: str | None = None
    target_type: Literal["automation", "workflow"] = "automation"
    target_id: int | None = Field(default=None, ge=1)
    instruction: str = Field(default="", max_length=2000)
    requires_approval: bool = True


class ScheduleUpdateReq(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    schedule_type: Literal["once", "daily", "weekly", "monthly", "custom_interval"] | None = None
    schedule_config: dict[str, Any] | None = None
    timezone: str | None = None
    instruction: str | None = Field(default=None, max_length=2000)
    status: Literal["active", "paused", "cancelled"] | None = None
    requires_approval: bool | None = None


class AddWorkspaceReq(BaseModel):
    path: str = Field(min_length=1, max_length=1024)
    name: str | None = Field(default=None, max_length=100)
    kind: str = "automation"
    read_only: bool = False


class OrganizeFilesReq(BaseModel):
    directory: str = Field(min_length=1, max_length=1024)
    categories: list[str] | None = None
    preview_only: bool = True
    create_backup: bool = True
    overwrite: bool = False
    approved: bool = False


class FileOpReq(BaseModel):
    operation: Literal["create_folder", "rename", "copy", "move", "delete"]
    path: str | None = None
    src: str | None = None
    dst: str | None = None
    new_name: str | None = None
    overwrite: bool = False
    approved: bool = False


class SummarizeDocReq(BaseModel):
    path: str = Field(min_length=1, max_length=1024)


class LaunchAppReq(BaseModel):
    app: str = Field(min_length=1, max_length=80)
    target_path: str | None = None


class CloseAppReq(BaseModel):
    pid: int | None = None
    name: str | None = None
    force: bool = False
    approved: bool = False


class FocusWindowReq(BaseModel):
    query: str = Field(min_length=1, max_length=120)


class SaveProfileReq(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    apps: list[dict[str, str]]
    description: str = ""


class ClipboardSettingsReq(BaseModel):
    enabled: bool


class ClipboardProcessReq(BaseModel):
    action: Literal["read", "summarize", "rewrite", "translate", "format_code", "generate_reply", "save_snippet"] = "read"
    permission_granted: bool = False
    target_language: str = "Spanish"
    save_snippet: bool = False
    snippet_title: str | None = None


class MemoryCreateReq(BaseModel):
    category: str = Field(min_length=1, max_length=40)
    key: str = Field(default="", max_length=120)
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=8000)
    metadata: dict[str, Any] | None = None


class MemoryUpdateReq(BaseModel):
    category: str | None = None
    title: str | None = Field(default=None, max_length=200)
    content: str | None = Field(default=None, max_length=8000)
    metadata: dict[str, Any] | None = None


# ============================================================ Automation Tasks
@router.post("/automation/tasks")
async def create_automation_task(req: CreateAutomationTaskReq):
    try:
        return await automation_executor.create_task_from_instruction(
            provider_manager,
            req.instruction.strip(),
            conversation_id=req.conversation_id,
            steps_override=req.steps,
        )
    except Exception as exc:
        raise _http_err(exc) from exc


@router.get("/automation/tasks")
async def list_automation_tasks(limit: int = Query(30, ge=1, le=100)):
    return {"tasks": auto_history.list_tasks(limit=limit)}


@router.get("/automation/tasks/{task_id}")
async def get_automation_task(task_id: int):
    t = auto_history.get_task(task_id)
    if not t:
        raise HTTPException(status_code=404, detail=f"Automation task #{task_id} not found.")
    return t


@router.post("/automation/tasks/{task_id}/approve")
async def approve_automation_task(task_id: int, req: ApproveAutomationReq | None = None):
    body = req or ApproveAutomationReq()
    try:
        return await run_in_threadpool(
            lambda: automation_executor.approve_and_run(
                task_id, approve_high_risk=body.approve_high_risk, background=body.background
            )
        )
    except Exception as exc:
        raise _http_err(exc) from exc


@router.post("/automation/tasks/{task_id}/reject")
async def reject_automation_task(task_id: int):
    try:
        return automation_executor.reject_task(task_id)
    except Exception as exc:
        raise _http_err(exc) from exc


@router.post("/automation/tasks/{task_id}/pause")
async def pause_automation_task(task_id: int):
    try:
        return automation_executor.pause_task(task_id)
    except Exception as exc:
        raise _http_err(exc) from exc


@router.post("/automation/tasks/{task_id}/resume")
async def resume_automation_task(task_id: int):
    try:
        return automation_executor.resume_task(task_id)
    except Exception as exc:
        raise _http_err(exc) from exc


@router.post("/automation/tasks/{task_id}/cancel")
async def cancel_automation_task(task_id: int):
    try:
        return automation_executor.cancel_task(task_id)
    except Exception as exc:
        raise _http_err(exc) from exc


@router.post("/automation/executions/{execution_id}/undo")
async def undo_automation_execution(execution_id: int):
    try:
        return await run_in_threadpool(automation_executor.undo_execution, execution_id)
    except Exception as exc:
        raise _http_err(exc) from exc


@router.get("/automation/logs")
async def list_automation_logs(task_id: int | None = Query(default=None, ge=1), limit: int = Query(100, ge=1, le=500)):
    return {"logs": auto_history.list_logs(task_id=task_id, limit=limit)}


# ============================================================ Workflows
@router.get("/workflows")
async def list_workflows():
    return {"workflows": workflow_manager.list_workflows()}


@router.post("/workflows")
async def create_workflow(req: WorkflowReq):
    try:
        return workflow_manager.create_workflow(
            name=req.name,
            description=req.description,
            trigger_type=req.trigger_type,
            trigger_config=req.trigger_config,
            conditions=req.conditions,
            steps=req.steps,
            enabled=req.enabled,
        )
    except Exception as exc:
        raise _http_err(exc) from exc


@router.put("/workflows/{workflow_id}")
async def update_workflow(workflow_id: int, req: WorkflowUpdateReq):
    try:
        return workflow_manager.update_workflow(workflow_id, **req.model_dump(exclude_none=True))
    except Exception as exc:
        raise _http_err(exc) from exc


@router.delete("/workflows/{workflow_id}")
async def delete_workflow(workflow_id: int):
    try:
        workflow_manager.delete_workflow(workflow_id)
        return {"deleted": True, "workflow_id": workflow_id}
    except Exception as exc:
        raise _http_err(exc) from exc


@router.post("/workflows/{workflow_id}/run")
async def run_workflow(workflow_id: int, req: WorkflowRunReq | None = None):
    body = req or WorkflowRunReq()
    try:
        return await workflow_manager.run_workflow(
            workflow_id,
            provider_manager,
            auto_approve_low=body.auto_approve_low,
            approve_high_risk=body.approve_high_risk,
            background=body.background,
        )
    except Exception as exc:
        raise _http_err(exc) from exc


# ============================================================ Scheduler
@router.get("/scheduler/tasks")
async def list_scheduled_tasks():
    return {"tasks": task_scheduler.list_tasks()}


@router.post("/scheduler/tasks")
async def create_scheduled_task(req: ScheduleCreateReq):
    try:
        return task_scheduler.create_task(
            name=req.name,
            description=req.description,
            schedule_type=req.schedule_type,
            schedule_config=req.schedule_config,
            timezone_name=req.timezone,
            target_type=req.target_type,
            target_id=req.target_id,
            instruction=req.instruction,
            requires_approval=req.requires_approval,
        )
    except Exception as exc:
        raise _http_err(exc) from exc


@router.put("/scheduler/tasks/{task_id}")
async def update_scheduled_task(task_id: int, req: ScheduleUpdateReq):
    try:
        return task_scheduler.update_task(task_id, **req.model_dump(exclude_none=True))
    except Exception as exc:
        raise _http_err(exc) from exc


@router.delete("/scheduler/tasks/{task_id}")
async def delete_scheduled_task(task_id: int):
    try:
        task_scheduler.delete_task(task_id)
        return {"deleted": True, "task_id": task_id}
    except Exception as exc:
        raise _http_err(exc) from exc


@router.post("/scheduler/tasks/{task_id}/run-now")
async def run_scheduled_task_now(task_id: int):
    try:
        return await run_in_threadpool(lambda: task_scheduler.execute_due_task(task_id, run_key=f"manual-{task_id}-{__import__('time').time()}"))
    except Exception as exc:
        raise _http_err(exc) from exc


# ============================================================ File Manager
@router.get("/files/workspaces")
async def list_file_workspaces():
    return {"workspaces": workspace_guard.list_workspaces()}


@router.post("/files/workspaces")
async def add_file_workspace(req: AddWorkspaceReq):
    try:
        return workspace_guard.add_workspace(req.path, name=req.name, kind=req.kind, read_only=req.read_only)
    except Exception as exc:
        raise _http_err(exc) from exc


@router.delete("/files/workspaces/{workspace_id}")
async def remove_file_workspace(workspace_id: int):
    try:
        workspace_guard.remove_workspace(workspace_id)
        return {"removed": True, "workspace_id": workspace_id}
    except Exception as exc:
        raise _http_err(exc) from exc


@router.get("/files/search")
async def search_files_endpoint(
    directory: str = Query(..., min_length=1),
    q: str | None = None,
    extension: str | None = None,
    min_size_bytes: int | None = Query(default=None, ge=0),
    max_size_bytes: int | None = Query(default=None, ge=0),
    modified_after: str | None = None,
    modified_before: str | None = None,
    recursive: bool = True,
):
    try:
        return await run_in_threadpool(
            lambda: file_manager.search_files(
                directory,
                query=q,
                extension=extension,
                min_size_bytes=min_size_bytes,
                max_size_bytes=max_size_bytes,
                modified_after=modified_after,
                modified_before=modified_before,
                recursive=recursive,
            )
        )
    except Exception as exc:
        raise _http_err(exc) from exc


@router.post("/files/organize")
async def organize_files_endpoint(req: OrganizeFilesReq):
    try:
        if req.preview_only:
            return await run_in_threadpool(
                lambda: file_manager.preview_organize(req.directory, categories=req.categories)
            )
        return await run_in_threadpool(
            lambda: file_manager.organize_folder(
                req.directory,
                categories=req.categories,
                create_backup=req.create_backup,
                overwrite=req.overwrite,
                approved=req.approved,
            )
        )
    except Exception as exc:
        raise _http_err(exc) from exc


@router.get("/files/duplicates")
async def duplicates_endpoint(
    directory: str = Query(..., min_length=1),
    extension: str | None = None,
    min_size_bytes: int = Query(default=1, ge=0),
    recursive: bool = True,
):
    try:
        return await run_in_threadpool(
            lambda: file_manager.find_duplicates(
                directory, extension=extension, min_size_bytes=min_size_bytes, recursive=recursive
            )
        )
    except Exception as exc:
        raise _http_err(exc) from exc


@router.get("/files/sizes")
async def folder_sizes_endpoint(directory: str = Query(..., min_length=1)):
    try:
        return await run_in_threadpool(file_manager.folder_sizes, directory)
    except Exception as exc:
        raise _http_err(exc) from exc


@router.post("/files/summarize")
async def summarize_document_endpoint(req: SummarizeDocReq):
    try:
        return await file_manager.summarize_document(req.path, manager=provider_manager)
    except Exception as exc:
        raise _http_err(exc) from exc


@router.post("/files/operation")
async def file_operation_endpoint(req: FileOpReq):
    try:
        if req.operation == "create_folder":
            return file_manager.create_folder(req.path or "")
        if req.operation == "rename":
            return file_manager.rename_file(req.path or "", req.new_name or "", overwrite=req.overwrite, approved=req.approved)
        if req.operation == "copy":
            return file_manager.copy_file(req.src or "", req.dst or "", overwrite=req.overwrite, approved=req.approved)
        if req.operation == "move":
            return file_manager.move_file(req.src or "", req.dst or "", overwrite=req.overwrite, approved=req.approved)
        if req.operation == "delete":
            return file_manager.delete_file(req.path or "", approved=req.approved)
        raise HTTPException(status_code=422, detail="Unsupported file operation.")
    except Exception as exc:
        raise _http_err(exc) from exc


# ============================================================ Windows Apps
@router.get("/apps/running")
async def running_apps(sort_by: Literal["ram", "cpu"] = "ram", limit: int = Query(40, ge=1, le=150)):
    return await run_in_threadpool(lambda: app_manager.list_running_processes(sort_by=sort_by, limit=limit))


@router.get("/apps/installed")
async def installed_apps():
    return await run_in_threadpool(app_manager.list_installed_apps)


@router.post("/apps/launch")
async def launch_app_endpoint(req: LaunchAppReq):
    try:
        return await run_in_threadpool(lambda: app_manager.launch_app(req.app, target_path=req.target_path))
    except Exception as exc:
        raise _http_err(exc) from exc


@router.post("/apps/close")
async def close_app_endpoint(req: CloseAppReq):
    try:
        return await run_in_threadpool(
            lambda: app_manager.close_app(pid=req.pid, name=req.name, force=req.force, approved=req.approved)
        )
    except Exception as exc:
        raise _http_err(exc) from exc


@router.post("/apps/focus")
async def focus_app_endpoint(req: FocusWindowReq):
    try:
        return await run_in_threadpool(app_manager.focus_window, req.query)
    except Exception as exc:
        raise _http_err(exc) from exc


@router.get("/apps/profiles")
async def list_app_profiles():
    return {"profiles": app_manager.list_profiles()}


@router.post("/apps/profiles")
async def save_app_profile(req: SaveProfileReq):
    try:
        return app_manager.save_profile(req.name, req.apps, req.description)
    except Exception as exc:
        raise _http_err(exc) from exc


@router.post("/apps/profiles/{name}/launch")
async def launch_app_profile(name: str):
    try:
        return await run_in_threadpool(app_manager.launch_profile, name)
    except Exception as exc:
        raise _http_err(exc) from exc


# ============================================================ Clipboard Assistant
@router.get("/clipboard/status")
async def clipboard_status():
    s = settings_store.get_settings()
    return {"enabled": bool(s.get("clipboard_enabled", False))}


@router.put("/clipboard/settings")
async def clipboard_settings(req: ClipboardSettingsReq):
    settings_store.update_settings(SettingsUpdate(clipboard_enabled=req.enabled))
    return {"enabled": req.enabled}


@router.post("/clipboard/process")
async def clipboard_process(req: ClipboardProcessReq):
    try:
        return await process_clipboard(
            provider_manager,
            action=req.action,
            permission_granted=req.permission_granted,
            target_language=req.target_language,
            save_snippet=req.save_snippet,
            snippet_title=req.snippet_title,
        )
    except Exception as exc:
        raise _http_err(exc) from exc


# ============================================================ Personal Memory
@router.get("/memory/preferences")
async def list_personal_memory(
    category: str | None = None,
    q: str | None = None,
    limit: int = Query(100, ge=1, le=500),
):
    return {
        "items": personal_memory.list_items(category=category, q=q, limit=limit),
        "categories": sorted(personal_memory.VALID_CATEGORIES),
    }


@router.post("/memory/preferences")
async def create_personal_memory(req: MemoryCreateReq):
    try:
        return personal_memory.create_item(
            category=req.category,
            key=req.key,
            title=req.title,
            content=req.content,
            metadata=req.metadata,
        )
    except Exception as exc:
        raise _http_err(exc) from exc


@router.put("/memory/preferences/{memory_id}")
async def update_personal_memory(memory_id: int, req: MemoryUpdateReq):
    try:
        return personal_memory.update_item(memory_id, **req.model_dump(exclude_none=True))
    except Exception as exc:
        raise _http_err(exc) from exc


@router.delete("/memory/preferences/{memory_id}")
async def delete_personal_memory(memory_id: int):
    try:
        personal_memory.delete_item(memory_id)
        return {"deleted": True, "memory_id": memory_id}
    except Exception as exc:
        raise _http_err(exc) from exc
