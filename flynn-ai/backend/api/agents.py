"""Stage 6 Multi-Agent Orchestration & Self-Evaluation API endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from agents.coordinator import agent_coordinator
from agents.execution_manager import agent_execution_manager
from agents.registry import agent_registry
from context.summarizer import build_context_bundle
from evaluation.evaluator import task_evaluator
from intelligence.tool_router import tool_registry
from services import provider_manager

router = APIRouter(prefix="/api/agents", tags=["agents"])


class AgentUpdateReq(BaseModel):
    enabled: bool | None = None
    max_depth: int | None = Field(default=None, ge=1, le=5)
    max_tool_calls: int | None = Field(default=None, ge=1, le=40)
    timeout_s: float | None = Field(default=None, ge=10.0, le=300.0)


class ExecuteAgentReq(BaseModel):
    goal: str = Field(min_length=2, max_length=3000)
    agent_id: str | None = None
    conversation_id: int | None = Field(default=None, ge=1)
    project_id: int | None = Field(default=None, ge=1)
    auto_approve_low: bool = True
    background: bool = False


class ApproveExecReq(BaseModel):
    approve_high_risk: bool = False


@router.get("")
async def list_agents():
    return {"agents": agent_registry.list_agents(), "tools": tool_registry.list_tools()}


@router.get("/executions")
async def list_executions(limit: int = Query(default=30, ge=1, le=100)):
    return {"executions": agent_execution_manager.list_executions(limit=limit)}


@router.get("/delegations")
async def list_delegations(limit: int = Query(default=50, ge=1, le=200)):
    return {"delegations": agent_execution_manager.list_delegations(limit=limit)}


@router.get("/evaluations")
async def list_evaluations(limit: int = Query(default=30, ge=1, le=100)):
    return {"evaluations": task_evaluator.list_evaluations(limit=limit)}


@router.get("/executions/{exec_id:int}")
async def get_execution(exec_id: int):
    ex = agent_execution_manager.get(exec_id)
    if not ex:
        raise HTTPException(status_code=404, detail=f"Agent execution #{exec_id} not found.")
    return {"execution": ex}


@router.post("/execute")
async def execute_agent(req: ExecuteAgentReq):
    try:
        ctx = await build_context_bundle(
            conversation_id=req.conversation_id, query=req.goal, project_id=req.project_id, persist=False
        )
        ex = await agent_coordinator.execute_goal(
            provider_manager,
            goal=req.goal,
            agent_id=req.agent_id,
            conversation_id=req.conversation_id,
            context_bundle=ctx,
            auto_approve_low=req.auto_approve_low,
            background=req.background,
        )
        return {"execution": ex}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/executions/{exec_id:int}/approve")
async def approve_execution(exec_id: int, req: ApproveExecReq | None = None):
    try:
        ex = await agent_coordinator.approve_and_run(
            exec_id, provider_manager, approve_high_risk=bool(req.approve_high_risk if req else False)
        )
        return {"execution": ex}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/executions/{exec_id:int}/cancel")
async def cancel_execution(exec_id: int):
    try:
        ex = agent_execution_manager.cancel(exec_id, reason="user")
        return {"execution": ex}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/{agent_id}")
async def update_agent(agent_id: str, req: AgentUpdateReq):
    try:
        return {"agent": agent_registry.update(agent_id, **req.model_dump(exclude_none=True))}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
