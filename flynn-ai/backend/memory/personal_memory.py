"""Expanded searchable, categorized Personal Memory & Preferences store (Stage 5)."""
from __future__ import annotations

import json
import re
from typing import Any

from database import db, utcnow
from workspace.permission_manager import redact_secrets

VALID_CATEGORIES = frozenset({
    "preference",
    "frequent_app",
    "workspace",
    "workflow",
    "project_context",
    "automation_result",
    "shortcut",
    "clipboard_snippet",
})

_FORBIDDEN_KEY_SUBSTRINGS = ("password", "passwd", "api_key", "apikey", "secret", "token", "private_key", "credential")
_RAW_SECRET_RE = re.compile(
    r"(?:sk-[A-Za-z0-9_\-]{20,}|AIza[0-9A-Za-z\-_]{30,}|(?:ghp|gho|github_pat)_[A-Za-z0-9_]{20,}|"
    r"AKIA[0-9A-Z]{16}|-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|(?i:Bearer\s+)[A-Za-z0-9\-._~+/]{20,})"
)


def _hydrate(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    out = dict(row)
    out["approved"] = bool(out["approved"])
    raw = out.pop("metadata_json", "{}")
    try:
        out["metadata"] = json.loads(raw) if raw else {}
    except Exception:
        out["metadata"] = {}
    return out


def contains_secret(text: str) -> bool:
    return bool(_RAW_SECRET_RE.search(text or ""))


def _validate_safe_memory(key: str, title: str, content: str) -> None:
    low_k = (key or "").lower()
    low_t = (title or "").lower()
    if any(bad in low_k for bad in _FORBIDDEN_KEY_SUBSTRINGS) or any(bad in low_t for bad in _FORBIDDEN_KEY_SUBSTRINGS):
        raise ValueError("Refusing to store passwords, API keys, tokens, or credentials in personal memory.")
    if contains_secret(content):
        raise ValueError("Detected secret/API key pattern in memory content. Persistent storage refused.")


def list_items(
    *,
    category: str | None = None,
    q: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if category and category.strip():
        clauses.append("category=?")
        params.append(category.strip())
    if q and q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(title LIKE ? OR content LIKE ? OR key LIKE ?)")
        params.extend([like, like, like])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(limit, 500)))
    rows = db.query(f"SELECT * FROM personal_memory {where} ORDER BY updated_at DESC, id DESC LIMIT ?", tuple(params))
    return [_hydrate(r) for r in rows if r]  # type: ignore[misc]


def create_item(
    *,
    category: str,
    key: str = "",
    title: str,
    content: str,
    metadata: dict[str, Any] | None = None,
    source: str = "user",
    approved: bool = True,
) -> dict[str, Any]:
    cat = (category or "").strip().lower()
    if cat not in VALID_CATEGORIES:
        raise ValueError(f"Invalid memory category '{cat}'. Allowed: {', '.join(sorted(VALID_CATEGORIES))}.")
    _validate_safe_memory(key, title, content)
    now = utcnow()
    safe_content = redact_secrets(content.strip())[:8000]
    safe_meta = json.dumps(metadata or {})
    cur = db.execute(
        "INSERT INTO personal_memory(category, key, title, content, metadata_json, source, approved, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (cat, key.strip()[:120], title.strip()[:200], safe_content, safe_meta, source[:40], 1 if approved else 0, now, now),
    )
    db.audit("personal_memory_created", memory_id=cur.lastrowid, category=cat, key=key[:60])
    return _hydrate(db.query_one("SELECT * FROM personal_memory WHERE id=?", (cur.lastrowid,))) or {}


def update_item(
    memory_id: int,
    *,
    title: str | None = None,
    content: str | None = None,
    category: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    existing = db.query_one("SELECT * FROM personal_memory WHERE id=?", (memory_id,))
    if not existing:
        raise KeyError(f"Memory entry #{memory_id} not found.")
    new_cat = (category or existing["category"]).strip().lower()
    if new_cat not in VALID_CATEGORIES:
        raise ValueError(f"Invalid memory category '{new_cat}'.")
    new_title = (title if title is not None else existing["title"]).strip()
    new_content = (content if content is not None else existing["content"]).strip()
    _validate_safe_memory(existing["key"], new_title, new_content)
    new_meta = json.dumps(metadata) if metadata is not None else existing["metadata_json"]
    db.execute(
        "UPDATE personal_memory SET category=?, title=?, content=?, metadata_json=?, updated_at=? WHERE id=?",
        (new_cat, new_title[:200], redact_secrets(new_content)[:8000], new_meta, utcnow(), memory_id),
    )
    return _hydrate(db.query_one("SELECT * FROM personal_memory WHERE id=?", (memory_id,))) or {}


def delete_item(memory_id: int) -> bool:
    cur = db.execute("DELETE FROM personal_memory WHERE id=?", (memory_id,))
    if cur.rowcount == 0:
        raise KeyError(f"Memory entry #{memory_id} not found.")
    db.audit("personal_memory_deleted", memory_id=memory_id)
    return True
