"""Stage 2 Autonomous Agent API endpoints and WebSocket live stream."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from agent.executor import agent_executor
from agent.task_manager import task_manager, ws_hub
from ai.provider import ProviderError
from memory import agent_memory
from memory.conversation import conversations
from security import verify_websocket
from services import provider_manager

router = APIRouter(tags=["agent"])


class PlanRequest(BaseModel):
    goal: str = Field(min_length=1, max_length=4000)
    conversation_id: int | None = Field(default=None, ge=1)
    include_vision: bool = True


class StartRequest(BaseModel):
    task_id: int = Field(ge=1)


class ApproveTaskRequest(BaseModel):
    approve_high_risk: bool = False


class RejectTaskRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


def _task_or_404(task_id: int) -> dict:
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Autonomous task #{task_id} not found.")
    return task


@router.post("/api/agent/plan")
async def agent_plan(req: PlanRequest):
    goal = req.goal.strip()
    if not goal:
        raise HTTPException(status_code=422, detail="Goal is empty.")
    conv_id = conversations.ensure(req.conversation_id) if req.conversation_id else None
    try:
        return await task_manager.create_plan(
            provider_manager,
            goal=goal,
            conversation_id=conv_id,
            include_vision=req.include_vision,
        )
    except ProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/api/agent/start")
async def agent_start(req: StartRequest):
    _task_or_404(req.task_id)
    try:
        return task_manager.start_task(req.task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/api/agent/tasks")
async def agent_list_tasks(limit: int = Query(25, ge=1, le=100)):
    return {"tasks": task_manager.list_tasks(limit), "executor": agent_executor.status()}


@router.get("/api/agent/tasks/{task_id}")
async def agent_get_task(task_id: int):
    return _task_or_404(task_id)


@router.delete("/api/agent/tasks")
async def agent_delete_tasks():
    deleted = task_manager.delete_history()
    return {"deleted": deleted}


@router.post("/api/agent/tasks/{task_id}/approve")
async def agent_approve(task_id: int, req: ApproveTaskRequest | None = None):
    body = req or ApproveTaskRequest()
    try:
        return task_manager.approve_task(task_id, approve_high_risk=body.approve_high_risk)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/api/agent/tasks/{task_id}/reject")
async def agent_reject(task_id: int, req: RejectTaskRequest | None = None):
    body = req or RejectTaskRequest()
    try:
        return task_manager.reject_task(task_id, reason=body.reason)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/api/agent/tasks/{task_id}/pause")
async def agent_pause(task_id: int):
    try:
        return task_manager.pause_task(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/api/agent/tasks/{task_id}/resume")
async def agent_resume(task_id: int):
    try:
        return task_manager.resume_task(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/api/agent/tasks/{task_id}/stop")
async def agent_stop(task_id: int):
    try:
        return task_manager.stop_task(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/agent/tasks/{task_id}/logs")
async def agent_logs(task_id: int, limit: int = Query(200, ge=1, le=1000)):
    _task_or_404(task_id)
    return {"logs": agent_memory.get_execution_logs(task_id, limit=limit)}


@router.websocket("/ws/agent")
async def agent_websocket(ws: WebSocket):
    if not await verify_websocket(ws):
        await ws.close(code=4401)
        return
    await ws_hub.connect(ws)
    try:
        await ws.send_json({
            "event": "connected",
            "data": {"executor": agent_executor.status(), "tasks": task_manager.list_tasks(10)},
        })
        while True:
            # Keep connection open; allow lightweight client ping
            msg = await ws.receive_text()
            if msg == "ping":
                await ws.send_json({"event": "pong", "data": {"executor": agent_executor.status()}})
    except WebSocketDisconnect:
        ws_hub.disconnect(ws)
    except Exception:
        ws_hub.disconnect(ws)
