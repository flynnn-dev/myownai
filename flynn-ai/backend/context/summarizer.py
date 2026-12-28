"""ContextSummarizer: builds compact context bundles and manages expiring context_snapshots."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from context.collector import context_collector
from context.permission_manager import context_permissions
from context.ranker import context_ranker
from context.resolver import context_resolver
from database import db


async def build_context_bundle(
    *,
    conversation_id: int | None = None,
    query: str = "",
    project_id: int | None = None,
    persist: bool = False,
) -> dict[str, Any]:
    pol = context_permissions.policy()
    collected = context_collector.collect(conversation_id=conversation_id, project_id=project_id)
    if not collected["enabled"]:
        return {
            "enabled": False,
            "policy": pol,
            "resolved": {"references": [], "active_project_id": project_id, "ambiguous": False, "clarification_question": None},
            "ranked_items": [],
            "summary_text": "",
            "active_app": None,
            "browser_url": None,
        }
    resolved = context_resolver.resolve(query, collected, explicit_project_id=project_id)
    ranked = context_ranker.rank(query, collected["items"], top_k=8)
    summary_text = "\n".join(f"- [{r['source']}] {r['text']}" for r in ranked)
    bundle = {
        "enabled": True,
        "policy": pol,
        "resolved": resolved,
        "ranked_items": ranked,
        "summary_text": summary_text,
        "active_app": resolved.get("active_app"),
        "browser_url": resolved.get("browser_url"),
        "active_project_id": resolved.get("active_project_id"),
    }
    if persist:
        now = datetime.now(timezone.utc)
        exp = (now + timedelta(minutes=max(5, pol["ttl_minutes"]))).isoformat(timespec="milliseconds")
        db.execute(
            "INSERT INTO context_snapshots(conversation_id, active_project_id, active_app, browser_url, summary, payload_json, expires_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                conversation_id,
                resolved.get("active_project_id"),
                resolved.get("active_app"),
                resolved.get("browser_url"),
                summary_text[:3000],
                json.dumps({"resolved": resolved, "ranked_count": len(ranked)}),
                exp,
                now.isoformat(timespec="milliseconds"),
            ),
        )
    return bundle


def clear_snapshots(conversation_id: int | None = None) -> int:
    if conversation_id:
        cur = db.execute("DELETE FROM context_snapshots WHERE conversation_id=?", (conversation_id,))
    else:
        cur = db.execute("DELETE FROM context_snapshots")
    return int(cur.rowcount or 0)
