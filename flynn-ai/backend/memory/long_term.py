"""Advanced Long-Term Memory (Stage 6).

Components:
- MemoryPrivacyManager (blocks secrets/credentials/audio, marks sensitive updates for approval)
- MemoryConflictResolver (deduplication & conflict linking)
- MemoryRanker / MemoryRetriever (semantic cosine + keyword + recency + importance)
- MemoryUpdater (create/update/approve/delete/expire/export)
- MemoryExtractor (conservative non-sensitive turn extraction)
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from ai import gemini_sdk
from database import db, utcnow
from memory.personal_memory import contains_secret
from workspace.permission_manager import redact_secrets

MEMORY_CATEGORIES = (
    "user_preference",
    "project",
    "workflow",
    "conversation",
    "technical_decision",
    "frequent_command",
    "approved_routine",
    "task_history",
    "important_reference",
)

_FORBIDDEN_TERMS = ("password", "passwd", "api_key", "apikey", "secret key", "private key", "access token", "bearer ", "audio_b64")
_PREF_TRIGGER_RE = re.compile(r"\b(i prefer|remember that|my favorite|always use|default to)\b", re.IGNORECASE)


def _hydrate(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    out = dict(row)
    out["approved"] = bool(out.get("approved"))
    out["requires_approval"] = bool(out.get("requires_approval"))
    try:
        out["tags"] = json.loads(out.pop("tags_json", "[]") or "[]")
    except Exception:
        out["tags"] = []
    out.pop("embedding_json", None)
    return out


class MemoryPrivacyManager:
    def validate(self, title: str, content: str) -> None:
        combo = f"{title}\n{content}".lower()
        if any(t in combo for t in _FORBIDDEN_TERMS):
            raise ValueError("Refusing to store credentials, API keys, tokens, or raw audio in long-term memory.")
        if contains_secret(title) or contains_secret(content):
            raise ValueError("Detected secret/key pattern in memory entry. Storage blocked.")

    def needs_approval(self, category: str, source: str) -> bool:
        if source == "user":
            return False
        return category in ("user_preference", "approved_routine", "technical_decision")


class MemoryConflictResolver:
    def check(self, category: str, title: str, content: str, embedding: list[float]) -> tuple[dict[str, Any] | None, str | None]:
        norm_title = re.sub(r"\s+", " ", (title or "").strip().lower())
        norm_content = re.sub(r"\s+", " ", (content or "").strip().lower())
        rows = db.query("SELECT id, title, content, embedding_json FROM memory_entries WHERE category=? ORDER BY id DESC LIMIT 100", (category,))
        for r in rows:
            rt = re.sub(r"\s+", " ", (r["title"] or "").strip().lower())
            rc = re.sub(r"\s+", " ", (r["content"] or "").strip().lower())
            if rt == norm_title and rc == norm_content:
                return r, "duplicate"
            if rt == norm_title and rc != norm_content:
                return r, "conflict"
            if embedding and r.get("embedding_json"):
                try:
                    other_vec = json.loads(r["embedding_json"])
                    if len(other_vec) == len(embedding) and gemini_sdk.cosine_similarity(embedding, other_vec) >= 0.94:
                        return r, "duplicate"
                except Exception:
                    pass
        return None, None


class LongTermMemory:
    def __init__(self) -> None:
        self.privacy = MemoryPrivacyManager()
        self.conflicts = MemoryConflictResolver()

    async def create(
        self,
        *,
        category: str,
        title: str,
        content: str,
        tags: list[str] | None = None,
        importance: float = 0.5,
        source: str = "user",
        approved: bool | None = None,
        requires_approval: bool | None = None,
        ttl_days: int | None = None,
        allow_live_embed: bool = False,
    ) -> dict[str, Any]:
        cat = (category or "").strip().lower()
        if cat not in MEMORY_CATEGORIES:
            raise ValueError(f"Invalid memory category '{cat}'. Allowed: {', '.join(MEMORY_CATEGORIES)}.")
        self.privacy.validate(title, content)
        safe_title = redact_secrets(title.strip())[:200]
        safe_content = redact_secrets(content.strip())[:8000]
        if not safe_title or not safe_content:
            raise ValueError("Memory title and content are required.")

        vec, _src = await gemini_sdk.embed_text(f"{safe_title}\n{safe_content}", allow_live=allow_live_embed)
        match, kind = self.conflicts.check(cat, safe_title, safe_content, vec)
        if kind == "duplicate" and match is not None:
            db.execute("UPDATE memory_entries SET updated_at=?, access_count=access_count+1 WHERE id=?", (utcnow(), match["id"]))
            existing = self.get(int(match["id"])) or {}
            return {**existing, "deduplicated": True}

        req_app = self.privacy.needs_approval(cat, source) if requires_approval is None else bool(requires_approval)
        is_app = (not req_app) if approved is None else bool(approved)
        conflict_of = int(match["id"]) if kind == "conflict" and match else None
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(days=max(1, int(ttl_days)))).isoformat(timespec="milliseconds") if ttl_days else None
        uid = f"mem_{uuid.uuid4().hex[:12]}"
        cur = db.execute(
            "INSERT INTO memory_entries(entry_uid, category, title, content, tags_json, embedding_json, importance, source, approved, requires_approval, conflict_of_id, expires_at, access_count, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)",
            (
                uid,
                cat,
                safe_title,
                safe_content,
                json.dumps([str(t).strip()[:40] for t in (tags or []) if str(t).strip()][:12]),
                json.dumps(vec),
                max(0.0, min(1.0, float(importance))),
                source[:40],
                1 if is_app else 0,
                1 if req_app else 0,
                conflict_of,
                expires_at,
                now.isoformat(timespec="milliseconds"),
                now.isoformat(timespec="milliseconds"),
            ),
        )
        db.audit("long_term_memory_created", memory_id=cur.lastrowid, category=cat, conflict_of=conflict_of, approved=is_app)
        entry = self.get(int(cur.lastrowid)) or {}
        if conflict_of:
            entry["conflict_detected"] = True
        return entry

    def get(self, memory_id: int) -> dict[str, Any] | None:
        return _hydrate(db.query_one("SELECT * FROM memory_entries WHERE id=?", (memory_id,)))

    def list_entries(
        self,
        *,
        category: str | None = None,
        limit: int = 100,
        include_unapproved: bool = True,
    ) -> list[dict[str, Any]]:
        now_iso = utcnow()
        clauses = ["(expires_at IS NULL OR expires_at > ?)"]
        params: list[Any] = [now_iso]
        if category and category.strip():
            clauses.append("category=?")
            params.append(category.strip())
        if not include_unapproved:
            clauses.append("approved=1")
        params.append(max(1, min(int(limit), 500)))
        rows = db.query(
            f"SELECT * FROM memory_entries WHERE {' AND '.join(clauses)} ORDER BY updated_at DESC, id DESC LIMIT ?",
            tuple(params),
        )
        return [_hydrate(r) for r in rows if r]  # type: ignore[misc]

    async def search(
        self,
        query: str,
        *,
        category: str | None = None,
        limit: int = 10,
        semantic: bool = True,
        include_unapproved: bool = False,
        allow_live_embed: bool = False,
    ) -> list[dict[str, Any]]:
        now_iso = utcnow()
        clauses = ["(expires_at IS NULL OR expires_at > ?)"]
        params: list[Any] = [now_iso]
        if category and category.strip():
            clauses.append("category=?")
            params.append(category.strip())
        if not include_unapproved:
            clauses.append("approved=1")
        rows = db.query(
            f"SELECT * FROM memory_entries WHERE {' AND '.join(clauses)} ORDER BY updated_at DESC LIMIT 300",
            tuple(params),
        )
        if not rows:
            return []
        q_clean = (query or "").strip().lower()
        q_tokens = set(re.findall(r"[a-z0-9]{2,}", q_clean))
        q_vec = (await gemini_sdk.embed_text(q_clean, allow_live=allow_live_embed))[0] if (semantic and q_clean) else []

        scored: list[dict[str, Any]] = []
        for r in rows:
            hay = f"{r['title']} {r['content']} {r.get('tags_json', '')}".lower()
            h_tokens = set(re.findall(r"[a-z0-9]{2,}", hay))
            kw_score = (len(q_tokens & h_tokens) / max(1, len(q_tokens))) if q_tokens else 0.0
            if q_clean and q_clean in hay:
                kw_score = max(kw_score, 0.85)
            sem_score = 0.0
            if q_vec and r.get("embedding_json"):
                try:
                    vec = json.loads(r["embedding_json"])
                    if len(vec) == len(q_vec):
                        sem_score = max(0.0, gemini_sdk.cosine_similarity(q_vec, vec))
                except Exception:
                    pass
            imp = float(r.get("importance", 0.5))
            total = round(0.45 * kw_score + 0.40 * sem_score + 0.15 * imp, 4) if q_clean else round(imp, 4)
            if not q_clean or total >= 0.12 or kw_score > 0:
                item = _hydrate(r)
                if item:
                    item["score"] = total
                    scored.append(item)

        scored.sort(key=lambda x: x["score"], reverse=True)
        top = scored[:max(1, min(int(limit), 50))]
        for item in top:
            db.execute("UPDATE memory_entries SET access_count=access_count+1 WHERE id=?", (item["id"],))
        return top

    async def update(
        self,
        memory_id: int,
        *,
        title: str | None = None,
        content: str | None = None,
        category: str | None = None,
        tags: list[str] | None = None,
        importance: float | None = None,
        approved: bool | None = None,
        ttl_days: int | None = None,
    ) -> dict[str, Any]:
        existing = db.query_one("SELECT * FROM memory_entries WHERE id=?", (memory_id,))
        if not existing:
            raise KeyError(f"Memory entry #{memory_id} not found.")
        new_cat = (category or existing["category"]).strip().lower()
        if new_cat not in MEMORY_CATEGORIES:
            raise ValueError(f"Invalid memory category '{new_cat}'.")
        new_title = title.strip() if title is not None else existing["title"]
        new_content = content.strip() if content is not None else existing["content"]
        self.privacy.validate(new_title, new_content)
        safe_title = redact_secrets(new_title)[:200]
        safe_content = redact_secrets(new_content)[:8000]
        new_tags = json.dumps(tags) if tags is not None else existing["tags_json"]
        new_imp = max(0.0, min(1.0, float(importance))) if importance is not None else float(existing["importance"])
        new_app = (1 if approved else 0) if approved is not None else int(existing["approved"])
        new_exp = (
            (datetime.now(timezone.utc) + timedelta(days=max(1, int(ttl_days)))).isoformat(timespec="milliseconds")
            if ttl_days is not None
            else existing["expires_at"]
        )
        vec, _ = await gemini_sdk.embed_text(f"{safe_title}\n{safe_content}", allow_live=False)
        db.execute(
            "UPDATE memory_entries SET category=?, title=?, content=?, tags_json=?, embedding_json=?, importance=?, approved=?, expires_at=?, updated_at=? WHERE id=?",
            (new_cat, safe_title, safe_content, new_tags, json.dumps(vec), new_imp, new_app, new_exp, utcnow(), memory_id),
        )
        return self.get(memory_id) or {}

    def delete(self, memory_id: int) -> bool:
        cur = db.execute("DELETE FROM memory_entries WHERE id=?", (memory_id,))
        if cur.rowcount == 0:
            raise KeyError(f"Memory entry #{memory_id} not found.")
        db.audit("long_term_memory_deleted", memory_id=memory_id)
        return True

    def export(self, fmt: str = "json") -> dict[str, Any]:
        entries = self.list_entries(limit=500, include_unapproved=True)
        if fmt == "markdown":
            lines = ["# FLYNN Long-Term Memory Export", ""]
            for e in entries:
                lines.append(f"## [{e['category']}] {e['title']}")
                lines.append(f"- Approved: {e['approved']} | Importance: {e['importance']} | Source: {e['source']}")
                lines.append(e["content"])
                lines.append("")
            return {"format": "markdown", "count": len(entries), "content": "\n".join(lines)}
        return {"format": "json", "count": len(entries), "entries": entries}

    async def maybe_extract_from_turn(self, user_message: str, assistant_reply: str, *, source: str = "conversation") -> dict[str, Any] | None:
        if not user_message or not _PREF_TRIGGER_RE.search(user_message):
            return None
        try:
            if contains_secret(user_message):
                return None
            return await self.create(
                category="user_preference",
                title=f"Preference note: {user_message[:60]}",
                content=user_message[:500],
                source=source,
                approved=False,
                requires_approval=True,
                importance=0.65,
                allow_live_embed=False,
            )
        except Exception:
            return None


long_term_memory = LongTermMemory()
