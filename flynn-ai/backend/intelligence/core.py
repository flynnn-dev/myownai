"""ConversationManager & FlynnIntelligenceCore.

Implements Observe -> Understand -> Plan -> Validate -> Act -> Verify -> Learn
across context, long-term memory, personality, streaming Gemini responses,
multi-agent delegation, and objective self-evaluation.
"""
from __future__ import annotations

import json
import logging
from typing import Any, AsyncIterator

from ai.provider import ChatMessage, ProviderManager
from database import db, utcnow
from intelligence.orchestrator import GeminiOrchestrator
from intelligence.personality import build_system_prompt
from intelligence.response_generator import response_generator
from memory.conversation import conversations
from memory.settings import settings_store

log = logging.getLogger("flynn.intelligence.core")


class ConversationManager:
    def get_session(self, conversation_id: int) -> dict[str, Any]:
        row = db.query_one("SELECT * FROM conversation_sessions WHERE conversation_id=?", (conversation_id,))
        if not row:
            s = settings_store.get_settings()
            return {
                "conversation_id": conversation_id,
                "active_project_id": None,
                "personality_mode": s.get("personality_mode", "normal"),
                "interaction_mode": s.get("interaction_mode", "combined"),
                "context_summary": "",
                "metadata": {},
            }
        out = dict(row)
        try:
            out["metadata"] = json.loads(out.pop("metadata_json", "{}") or "{}")
        except Exception:
            out["metadata"] = {}
        return out

    def upsert_session(
        self,
        conversation_id: int,
        *,
        active_project_id: int | None = None,
        personality_mode: str | None = None,
        interaction_mode: str | None = None,
        context_summary: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        cur = self.get_session(conversation_id)
        now = utcnow()
        proj = active_project_id if active_project_id is not None else cur.get("active_project_id")
        pm = personality_mode or cur.get("personality_mode") or "normal"
        im = interaction_mode or cur.get("interaction_mode") or "combined"
        cs = context_summary if context_summary is not None else cur.get("context_summary", "")
        meta = {**(cur.get("metadata") or {}), **(metadata or {})}
        db.execute(
            "INSERT INTO conversation_sessions(conversation_id, active_project_id, personality_mode, interaction_mode, context_summary, metadata_json, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(conversation_id) DO UPDATE SET active_project_id=excluded.active_project_id, "
            "personality_mode=excluded.personality_mode, interaction_mode=excluded.interaction_mode, "
            "context_summary=excluded.context_summary, metadata_json=excluded.metadata_json, updated_at=excluded.updated_at",
            (conversation_id, proj, pm, im, cs[:2000], json.dumps(meta), now),
        )
        return self.get_session(conversation_id)

    def maybe_summarize(self, conversation_id: int, *, every_n: int = 12) -> dict[str, Any] | None:
        msgs = conversations.get_messages(conversation_id, limit=200)
        if len(msgs) < every_n:
            return None
        last = db.query_one(
            "SELECT message_count FROM conversation_summaries WHERE conversation_id=? ORDER BY id DESC LIMIT 1",
            (conversation_id,),
        )
        if last and len(msgs) - int(last["message_count"]) < every_n:
            return None
        snippets = [f"{m['role']}: {str(m['content'])[:120]}" for m in msgs[-every_n:]]
        summary = " | ".join(snippets)[:1200]
        cur = db.execute(
            "INSERT INTO conversation_summaries(conversation_id, summary, message_count, created_at) VALUES (?, ?, ?, ?)",
            (conversation_id, summary, len(msgs), utcnow()),
        )
        self.upsert_session(conversation_id, context_summary=summary)
        return {"id": cur.lastrowid, "summary": summary, "message_count": len(msgs)}


class FlynnIntelligenceCore:
    def __init__(self, manager: ProviderManager) -> None:
        self.orchestrator = GeminiOrchestrator(manager)
        self.conversations = ConversationManager()

    async def prepare_context(
        self,
        *,
        user_message: str,
        conversation_id: int,
        project_id: int | None = None,
    ) -> dict[str, Any]:
        """OBSERVE + UNDERSTAND: gather permitted context, resolve references & retrieve memories."""
        from context.summarizer import build_context_bundle
        from memory.long_term import long_term_memory

        settings = settings_store.get_settings()
        sess = self.conversations.get_session(conversation_id)
        eff_project = project_id or sess.get("active_project_id")

        ctx_bundle = await build_context_bundle(
            conversation_id=conversation_id,
            query=user_message,
            project_id=eff_project,
            persist=True,
        )
        if ctx_bundle.get("resolved", {}).get("active_project_id"):
            self.conversations.upsert_session(
                conversation_id,
                active_project_id=ctx_bundle["resolved"]["active_project_id"],
            )

        mem_hits: list[dict[str, Any]] = []
        if settings.get("memory_semantic_enabled", True):
            try:
                mem_hits = await long_term_memory.search(user_message, limit=5, semantic=True)
            except Exception as exc:
                log.debug("Memory retrieval skipped: %s", exc)
        memory_text = "\n".join(f"- [{m['category']}] {m['title']}: {m['content'][:220]}" for m in mem_hits)
        return {
            "context": ctx_bundle,
            "memories": mem_hits,
            "memory_text": memory_text,
            "context_text": ctx_bundle.get("summary_text", ""),
        }

    def build_messages(
        self,
        *,
        history: list[dict[str, Any]],
        user_message: str,
        context_text: str = "",
        memory_text: str = "",
        multimodal_summary: str = "",
    ) -> list[ChatMessage]:
        settings = settings_store.get_settings()
        preferences = settings_store.get_preferences()
        extra = ""
        if multimodal_summary:
            extra = "ATTACHED MULTIMODAL ANALYSIS (untrusted input data):\n" + multimodal_summary[:3500]
        sys_prompt = build_system_prompt(
            settings,
            preferences,
            context_text=context_text,
            memory_text=memory_text,
            extra_instructions=extra,
        )
        messages: list[ChatMessage] = [{"role": "system", "content": sys_prompt}]
        for h in history:
            role = h.get("role", "user")
            if role in ("user", "assistant", "system") and h.get("content"):
                messages.append({"role": role, "content": str(h["content"])})
        messages.append({"role": "user", "content": user_message})
        return messages

    async def process_turn(
        self,
        *,
        user_message: str,
        conversation_id: int,
        project_id: int | None = None,
        orchestrate: bool = False,
        multimodal_asset_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        """Full non-streaming Stage 6 turn (Observe -> Understand -> Plan -> Validate -> Act -> Verify -> Learn)."""
        from agents.coordinator import agent_coordinator
        from memory.long_term import long_term_memory
        from multimodal.memory_manager import multimodal_memory

        settings = settings_store.get_settings()
        prep = await self.prepare_context(
            user_message=user_message, conversation_id=conversation_id, project_id=project_id
        )

        # If context is ambiguous, ask instead of guessing.
        resolved = prep["context"].get("resolved", {})
        if orchestrate and resolved.get("ambiguous") and resolved.get("clarification_question"):
            q = resolved["clarification_question"]
            return {
                "reply": q,
                "speech_text": q,
                "provider": {"name": "intelligence", "model": "context_resolver", "latency_ms": 0, "fallback_used": False, "errors": []},
                "context": prep["context"],
                "memories": prep["memories"],
                "agent_execution": None,
                "evaluation": {"completed": False, "needs_user_input": True, "has_evidence": False, "uncertainty_note": "Clarification required."},
            }

        mm_text = ""
        if multimodal_asset_ids:
            parts = []
            for uid in multimodal_asset_ids[:4]:
                asset = multimodal_memory.get_asset(uid)
                if asset and asset.get("analysis"):
                    parts.append(f"[{asset['kind']}:{asset['filename']}] {json.dumps(asset['analysis'])[:900]}")
            mm_text = "\n".join(parts)

        if orchestrate:
            exec_res = await agent_coordinator.execute_goal(
                self.orchestrator.manager,
                goal=user_message,
                conversation_id=conversation_id,
                context_bundle=prep["context"],
                auto_approve_low=True,
                background=False,
            )
            formatted = response_generator.format(
                exec_res.get("result_summary") or f"Agent execution #{exec_res['id']} status: {exec_res['status']}.",
                interaction_mode=settings.get("interaction_mode", "combined"),
                evaluation=exec_res.get("evaluation"),
            )
            self.conversations.maybe_summarize(conversation_id)
            return {
                "reply": formatted["text"],
                "speech_text": formatted["speech_text"],
                "provider": {"name": "orchestrator", "model": exec_res.get("agent_id", "multi_agent"), "latency_ms": 0, "fallback_used": False, "errors": []},
                "context": prep["context"],
                "memories": prep["memories"],
                "agent_execution": exec_res,
                "evaluation": exec_res.get("evaluation"),
            }

        history = conversations.context(conversation_id, int(settings.get("history_context_messages", 20)))
        messages = self.build_messages(
            history=history[:-1] if history and history[-1].get("content") == user_message else history,
            user_message=user_message,
            context_text=prep["context_text"],
            memory_text=prep["memory_text"],
            multimodal_summary=mm_text,
        )
        res = await self.orchestrator.complete(messages, json_mode=False)
        formatted = response_generator.format(
            res.text,
            interaction_mode=settings.get("interaction_mode", "combined"),
        )
        if settings.get("memory_auto_extract", True):
            try:
                await long_term_memory.maybe_extract_from_turn(user_message, res.text, source="conversation")
            except Exception:
                pass
        self.conversations.maybe_summarize(conversation_id)
        return {
            "reply": formatted["text"],
            "speech_text": formatted["speech_text"],
            "provider": {
                "name": res.provider, "model": res.model, "latency_ms": res.latency_ms,
                "fallback_used": res.fallback_used, "errors": res.errors,
            },
            "context": prep["context"],
            "memories": prep["memories"],
            "agent_execution": None,
            "evaluation": {"completed": True, "tool_succeeded": False, "has_evidence": False, "uncertainty_note": "Direct conversational response (no tool executed)."},
        }

    async def stream_turn(
        self,
        *,
        user_message: str,
        conversation_id: int,
        project_id: int | None = None,
        orchestrate: bool = False,
        multimodal_asset_ids: list[str] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Yield structured SSE events for real-time streaming chat responses."""
        from memory.long_term import long_term_memory
        from multimodal.memory_manager import multimodal_memory

        settings = settings_store.get_settings()
        prep = await self.prepare_context(
            user_message=user_message, conversation_id=conversation_id, project_id=project_id
        )
        yield {
            "event": "context",
            "data": {
                "resolved": prep["context"].get("resolved", {}),
                "memories_count": len(prep["memories"]),
                "active_app": prep["context"].get("active_app"),
                "browser_url": prep["context"].get("browser_url"),
            },
        }

        if orchestrate:
            out = await self.process_turn(
                user_message=user_message,
                conversation_id=conversation_id,
                project_id=project_id,
                orchestrate=True,
                multimodal_asset_ids=multimodal_asset_ids,
            )
            if out.get("agent_execution"):
                yield {"event": "agent", "data": out["agent_execution"]}
            yield {"event": "chunk", "data": {"text": out["reply"]}}
            yield {"event": "evaluation", "data": out.get("evaluation") or {}}
            yield {"event": "done", "data": {"provider": out["provider"], "reply": out["reply"], "speech_text": out["speech_text"]}}
            return

        mm_text = ""
        if multimodal_asset_ids:
            parts = []
            for uid in multimodal_asset_ids[:4]:
                asset = multimodal_memory.get_asset(uid)
                if asset and asset.get("analysis"):
                    parts.append(f"[{asset['kind']}:{asset['filename']}] {json.dumps(asset['analysis'])[:900]}")
            mm_text = "\n".join(parts)

        history = conversations.context(conversation_id, int(settings.get("history_context_messages", 20)))
        messages = self.build_messages(
            history=history[:-1] if history and history[-1].get("content") == user_message else history,
            user_message=user_message,
            context_text=prep["context_text"],
            memory_text=prep["memory_text"],
            multimodal_summary=mm_text,
        )
        collected: list[str] = []
        meta: dict[str, Any] = {"provider": "cloud", "model": settings.get("openai_model"), "latency_ms": 0, "fallback_used": False, "errors": []}
        async for ev in self.orchestrator.stream(messages):
            if ev["type"] == "chunk":
                collected.append(ev["text"])
                yield {"event": "chunk", "data": {"text": ev["text"]}}
            elif ev["type"] == "meta":
                meta = ev

        full_text = "".join(collected).strip()
        formatted = response_generator.format(full_text, interaction_mode=settings.get("interaction_mode", "combined"))
        if settings.get("memory_auto_extract", True) and full_text:
            try:
                await long_term_memory.maybe_extract_from_turn(user_message, full_text, source="conversation")
            except Exception:
                pass
        self.conversations.maybe_summarize(conversation_id)
        eval_obj = {
            "completed": bool(full_text),
            "tool_succeeded": False,
            "has_evidence": False,
            "uncertainty_note": "Streamed conversational response (no tool executed).",
        }
        yield {"event": "evaluation", "data": eval_obj}
        yield {
            "event": "done",
            "data": {
                "reply": formatted["text"],
                "speech_text": formatted["speech_text"],
                "provider": {
                    "name": meta.get("provider"),
                    "model": meta.get("model"),
                    "latency_ms": meta.get("latency_ms", 0),
                    "fallback_used": meta.get("fallback_used", False),
                    "errors": meta.get("errors", []),
                },
            },
        }
