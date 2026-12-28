"""Action approval workflow: approve / reject / execute / emergency stop."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from computer.executor import executor
from database import db
from memory.conversation import conversations
from memory.tasks import tasks

router = APIRouter(prefix="/api/actions", tags=["actions"])


class ApproveRequest(BaseModel):
    task_id: int = Field(ge=1)
    confirm_destructive: bool = False


class RejectRequest(BaseModel):
    task_id: int = Field(ge=1)
    reason: str | None = Field(default=None, max_length=500)


class ExecuteRequest(BaseModel):
    task_id: int = Field(ge=1)


def _get_or_404(task_id: int) -> dict:
    task = tasks.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task #{task_id} not found.")
    return task


@router.get("/tasks")
async def list_tasks(limit: int = Query(30, ge=1, le=200)):
    return {"tasks": tasks.list(limit), "executor": executor.status()}


@router.get("/tasks/{task_id}")
async def get_task(task_id: int):
    return _get_or_404(task_id)


@router.delete("/tasks")
async def delete_task_history():
    deleted = tasks.delete_history()
    db.audit("task_history_deleted", count=deleted)
    return {"deleted": deleted}


@router.post("/approve")
async def approve(req: ApproveRequest):
    task = _get_or_404(req.task_id)
    if task["status"] == "invalid":
        raise HTTPException(status_code=422, detail="This plan contains invalid actions and cannot be approved.")
    if task["status"] != "pending_approval":
        raise HTTPException(status_code=409, detail=f"Task is '{task['status']}', not awaiting approval.")
    if task["requires_confirmation"] and not req.confirm_destructive:
        raise HTTPException(status_code=409, detail="This plan contains potentially destructive actions. "
                                                    "Explicit confirmation (confirm_destructive=true) is required.")
    if not tasks.transition(req.task_id, ("pending_approval",), "approved"):
        raise HTTPException(status_code=409, detail="Task state changed; refresh and try again.")
    db.audit("task_approved", task_id=req.task_id, confirm_destructive=req.confirm_destructive)
    return tasks.get(req.task_id)


@router.post("/reject")
async def reject(req: RejectRequest):
    task = _get_or_404(req.task_id)
    if not tasks.transition(req.task_id, ("pending_approval", "approved", "invalid"), "rejected"):
        raise HTTPException(status_code=409, detail=f"Task is '{task['status']}' and can no longer be rejected.")
    tasks.cancel_remaining(req.task_id, "Rejected by user")
    db.execute("UPDATE actions SET status='cancelled' WHERE task_id=? AND status='invalid'", (req.task_id,))
    db.audit("task_rejected", task_id=req.task_id, reason=req.reason)
    if task.get("conversation_id"):
        note = f"Task #{req.task_id} was rejected by the user" + (f": {req.reason}" if req.reason else ".")
        conversations.add_message(task["conversation_id"], "system", note, task_id=req.task_id)
    return tasks.get(req.task_id)


@router.post("/execute")
async def execute(req: ExecuteRequest):
    task = _get_or_404(req.task_id)
    if task["status"] != "approved":
        raise HTTPException(status_code=409, detail=f"Task is '{task['status']}'. Only approved tasks can run.")
    try:
        executor.start(req.task_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return tasks.get(req.task_id)


@router.post("/stop")
async def emergency_stop():
    from fastapi.concurrency import run_in_threadpool
    from agent.executor import agent_executor

    s1 = await run_in_threadpool(executor.emergency_stop, "dashboard")
    s2 = await run_in_threadpool(agent_executor.stop, None, "dashboard")
    return {
        "stopped": bool(s1.get("stopped") or s2.get("stopped")),
        "task_id": s1.get("task_id") or s2.get("task_id"),
        "at": s1.get("at"),
    }
