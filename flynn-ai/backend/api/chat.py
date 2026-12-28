"""Chat (AI brain + planner + Stage 6 Intelligence Core & SSE streaming)."""
from __future__ import annotations

import json
import logging
import re

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from agent.task_manager import task_manager
from ai.planner import plan
from ai.provider import ProviderError
from automation.executor import automation_executor
from computer import screenshot
from database import db
from developer.agent import developer_agent
from intelligence.core import FlynnIntelligenceCore
from memory.conversation import conversations
from memory.settings import settings_store
from memory.tasks import tasks
from research.research_manager import research_manager
from services import provider_manager

router = APIRouter(prefix="/api", tags=["chat"])
log = logging.getLogger("flynn.chat")
intelligence_core = FlynnIntelligenceCore(provider_manager)


_AUTONOMOUS_HINT_RE = re.compile(
    r"(?i)\b(save (?:it|them|this|the file)|verify (?:that )?the file|on my desktop|on desktop|"
    r"navigate to|open website|fill (?:the )?form|browser|step[- ]by[- ]step|autonomous|resize window)\b"
)
_RESEARCH_HINT_RE = re.compile(
    r"(?i)\b(research|compare\s+.+\b(?:methods|assistants|products|services|tools|options|frameworks)|"
    r"prepare a report|cited report|with source links|search the web)\b"
)
_DEVELOPER_HINT_RE = re.compile(
    r"(?i)\b(create (?:a|an)\s+(?:react|laravel|python|fastapi|node|express|typescript|vue|next\.?js|portfolio)|"
    r"scaffold (?:a|an)|build (?:a|an)\s+(?:react|laravel|fastapi|portfolio|web app)|"
    r"review (?:my|the) code|code review|500 error|debug (?:my|this|the) (?:app|code|error)|"
    r"run (?:unit )?tests)\b"
)
_AUTOMATION_HINT_RE = re.compile(
    r"(?i)\b(organize (?:my )?(?:downloads|desktop|documents|folder)|"
    r"find (?:all )?(?:pdf|duplicate|large) files?|duplicate images|"
    r"larger than \d+\s*(?:gb|mb)|consuming the most ram|"
    r"remind me to|every monday|every morning|prepare my work environment)\b"
)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    conversation_id: int | None = Field(default=None, ge=1)
    attach_screenshot: bool | None = None
    autonomous: bool | None = None
    research: bool | None = None
    developer: bool | None = None
    automation: bool | None = None
    orchestrate: bool | None = None
    multimodal_asset_ids: list[str] | None = None
    project_id: int | None = Field(default=None, ge=1)


@router.post("/chat")
async def chat(req: ChatRequest):
    text = req.message.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Message is empty.")
    settings = settings_store.get_settings()
    preferences = settings_store.get_preferences()
    conv_id = conversations.ensure(req.conversation_id)
    history = conversations.context(conv_id, int(settings["history_context_messages"]))
    user_msg = conversations.add_message(conv_id, "user", text)

    if req.orchestrate or req.multimodal_asset_ids:
        try:
            out = await intelligence_core.process_turn(
                user_message=text,
                conversation_id=conv_id,
                project_id=req.project_id,
                orchestrate=bool(req.orchestrate),
                multimodal_asset_ids=req.multimodal_asset_ids,
            )
        except ProviderError as exc:
            db.audit("chat_failed", conversation_id=conv_id, error=str(exc))
            raise HTTPException(
                status_code=503,
                detail={"message": str(exc), "conversation_id": conv_id, "user_message": user_msg},
            ) from exc
        prov = out["provider"]
        assistant_msg = conversations.add_message(
            conv_id,
            "assistant",
            out["reply"],
            provider=prov.get("name"),
            model=prov.get("model"),
            task_id=(out.get("agent_execution") or {}).get("id"),
        )
        return {
            "conversation_id": conv_id,
            "user_message": user_msg,
            "assistant_message": assistant_msg,
            "task": None,
            "autonomous_task": None,
            "research_task": None,
            "development_task": None,
            "automation_task": None,
            "agent_execution": out.get("agent_execution"),
            "evaluation": out.get("evaluation"),
            "context": out.get("context"),
            "provider": {**prov, "structured": bool(out.get("agent_execution"))},
            "screenshot_attached": False,
        }

    use_automation = req.automation if req.automation is not None else (
        not req.autonomous and not req.research and not req.developer and bool(_AUTOMATION_HINT_RE.search(text))
    )
    if use_automation:
        at = await automation_executor.create_task_from_instruction(
            provider_manager,
            text,
            conversation_id=conv_id,
        )
        reply = (
            f"I've created Automation Plan #{at['id']} ({at['total_steps']} step(s), Risk: {at['risk_level']}). "
            "Review and approve it in the Automation & Productivity Center to execute."
        )
        assistant_msg = conversations.add_message(
            conv_id, "assistant", reply, provider="automation", model="planner", task_id=at["id"]
        )
        db.audit("chat_automation", conversation_id=conv_id, automation_task_id=at["id"])
        return {
            "conversation_id": conv_id,
            "user_message": user_msg,
            "assistant_message": assistant_msg,
            "task": None,
            "autonomous_task": None,
            "research_task": None,
            "development_task": None,
            "automation_task": at,
            "provider": {
                "name": "automation",
                "model": "planner",
                "latency_ms": 0,
                "fallback_used": False,
                "errors": [],
                "structured": True,
            },
            "screenshot_attached": False,
        }

    use_developer = req.developer if req.developer is not None else (
        not req.autonomous and not req.research and bool(_DEVELOPER_HINT_RE.search(text))
    )
    if use_developer:
        ttype = "bugfix" if ("error" in text.lower() or "debug" in text.lower()) else (
            "scaffold" if ("create" in text.lower() or "scaffold" in text.lower()) else "feature"
        )
        dtask = await developer_agent.create_task(
            provider_manager,
            objective=text,
            project_id=req.project_id,
            task_type=ttype,
            conversation_id=conv_id,
        )
        reply = (
            f"I've created Engineering Plan #{dtask['id']} ({len(dtask.get('proposed_changes') or [])} proposed file(s)). "
            "Review the plan, files, and commands in the Developer Workspace before approving execution."
        )
        assistant_msg = conversations.add_message(
            conv_id, "assistant", reply, provider="developer", model="planner", task_id=dtask["id"]
        )
        db.audit("chat_developer", conversation_id=conv_id, dev_task_id=dtask["id"])
        return {
            "conversation_id": conv_id,
            "user_message": user_msg,
            "assistant_message": assistant_msg,
            "task": None,
            "autonomous_task": None,
            "research_task": None,
            "development_task": dtask,
            "provider": {
                "name": "developer",
                "model": "planner",
                "latency_ms": 0,
                "fallback_used": False,
                "errors": [],
                "structured": True,
            },
            "screenshot_attached": False,
        }

    use_research = req.research if req.research is not None else (
        not req.autonomous and bool(_RESEARCH_HINT_RE.search(text))
    )
    if use_research:
        mode = "compare" if "compare" in text.lower() else "research"
        rtask = await research_manager.start_research(
            provider_manager,
            objective=text,
            mode=mode,
            conversation_id=conv_id,
            background=True,
        )
        reply = (
            f"I've started Research Task #{rtask['id']} using {rtask.get('search_provider') or 'web search'}. "
            "You can follow source collection, analysis, comparison tables, and cited report export in the Research Center."
        )
        assistant_msg = conversations.add_message(
            conv_id, "assistant", reply, provider="research", model=rtask.get("search_provider"), task_id=rtask["id"]
        )
        db.audit("chat_research", conversation_id=conv_id, research_task_id=rtask["id"])
        return {
            "conversation_id": conv_id,
            "user_message": user_msg,
            "assistant_message": assistant_msg,
            "task": None,
            "autonomous_task": None,
            "research_task": rtask,
            "provider": {
                "name": "research",
                "model": rtask.get("search_provider") or "open_public",
                "latency_ms": 0,
                "fallback_used": False,
                "errors": [],
                "structured": True,
            },
            "screenshot_attached": False,
        }

    use_autonomous = req.autonomous if req.autonomous is not None else bool(_AUTONOMOUS_HINT_RE.search(text))
    if use_autonomous:
        try:
            planned = await task_manager.create_plan(
                provider_manager,
                goal=text,
                conversation_id=conv_id,
                include_vision=True,
            )
        except ProviderError as exc:
            db.audit("chat_failed", conversation_id=conv_id, error=str(exc))
            raise HTTPException(
                status_code=503,
                detail={"message": str(exc), "conversation_id": conv_id, "user_message": user_msg},
            ) from exc
        atask = planned["task"]
        prov = planned["provider"]
        reply = (
            f"{atask['summary']} I've prepared a {atask['total_steps']}-step autonomous plan "
            f"(Risk Level {atask['approval_level']}). Review and approve it in the Autonomous Task Center to run."
        )
        assistant_msg = conversations.add_message(
            conv_id, "assistant", reply, provider=prov["name"], model=prov["model"], task_id=atask["id"]
        )
        db.audit("chat_autonomous", conversation_id=conv_id, task_id=atask["id"], provider=prov["name"])
        return {
            "conversation_id": conv_id,
            "user_message": user_msg,
            "assistant_message": assistant_msg,
            "task": None,
            "autonomous_task": atask,
            "provider": {**prov, "structured": True},
            "screenshot_attached": True,
        }

    attach = settings["attach_screenshot"] if req.attach_screenshot is None else req.attach_screenshot
    shot = None
    if attach:
        try:
            shot = await run_in_threadpool(screenshot.capture, 1280, 70)
        except Exception as exc:
            log.warning("Could not attach screenshot: %s", exc)

    try:
        result = await plan(provider_manager, history=history, user_message=user_msg["content"],
                            preferences=preferences, screenshot=shot)
    except ProviderError as exc:
        db.audit("chat_failed", conversation_id=conv_id, error=str(exc))
        raise HTTPException(status_code=503, detail={"message": str(exc), "conversation_id": conv_id,
                                                     "user_message": user_msg}) from exc

    task = None
    if result.actions:
        task = tasks.create(conversation_id=conv_id, instruction=text, summary=result.reply,
                            actions=result.actions, provider=result.provider)
        db.audit("task_proposed", task_id=task["id"], status=task["status"],
                 actions=[{"type": a["type"], "valid": a["valid"]} for a in result.actions])

    assistant_msg = conversations.add_message(conv_id, "assistant", result.reply, provider=result.provider,
                                              model=result.model, task_id=task["id"] if task else None)
    db.audit("chat", conversation_id=conv_id, provider=result.provider, model=result.model,
             fallback=result.fallback_used, latency_ms=result.latency_ms, screenshot=bool(shot))
    return {
        "conversation_id": conv_id,
        "user_message": user_msg,
        "assistant_message": assistant_msg,
        "task": task,
        "autonomous_task": None,
        "provider": {
            "name": result.provider,
            "model": result.model,
            "latency_ms": result.latency_ms,
            "fallback_used": result.fallback_used,
            "errors": result.provider_errors,
            "structured": result.raw_parse_ok,
        },
        "screenshot_attached": bool(shot),
    }


@router.post("/chat/stream")
async def chat_stream(req: ChatRequest):
    """Stream Stage 6 Intelligence Core turn events over Server-Sent Events (SSE)."""
    text = req.message.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Message is empty.")
    conv_id = conversations.ensure(req.conversation_id)
    user_msg = conversations.add_message(conv_id, "user", text)

    async def event_gen():
        yield f"event: user\ndata: {json.dumps({'conversation_id': conv_id, 'user_message': user_msg})}\n\n"
        full_reply = ""
        provider_info = {"name": "intelligence", "model": ""}
        exec_id = None
        try:
            async for ev in intelligence_core.stream_turn(
                user_message=text,
                conversation_id=conv_id,
                project_id=req.project_id,
                orchestrate=bool(req.orchestrate),
                multimodal_asset_ids=req.multimodal_asset_ids,
            ):
                if ev["event"] == "agent" and isinstance(ev.get("data"), dict):
                    exec_id = ev["data"].get("id")
                if ev["event"] == "done" and isinstance(ev.get("data"), dict):
                    full_reply = str(ev["data"].get("reply") or "")
                    provider_info = ev["data"].get("provider") or provider_info
                    assistant_msg = conversations.add_message(
                        conv_id,
                        "assistant",
                        full_reply,
                        provider=provider_info.get("name"),
                        model=provider_info.get("model"),
                        task_id=exec_id,
                    )
                    ev["data"]["conversation_id"] = conv_id
                    ev["data"]["assistant_message"] = assistant_msg
                yield f"event: {ev['event']}\ndata: {json.dumps(ev['data'], default=str)}\n\n"
        except ProviderError as exc:
            db.audit("chat_stream_failed", conversation_id=conv_id, error=str(exc))
            yield f"event: error\ndata: {json.dumps({'message': str(exc)})}\n\n"
        except Exception as exc:
            log.exception("chat_stream crashed")
            yield f"event: error\ndata: {json.dumps({'message': str(exc)})}\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
