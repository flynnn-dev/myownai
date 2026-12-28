"""Persistent conversation memory (SQLite)."""
from __future__ import annotations

import re

from database import db, utcnow

# Secrets must never be written to ordinary conversation memory.
_SECRET_PATTERNS = [
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"), "[REDACTED API KEY]"),
    (re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), "[REDACTED ACCESS KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"), "[REDACTED TOKEN]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}\b"), "[REDACTED API KEY]"),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b"), "[REDACTED JWT]"),
    (re.compile(r"(?i)\b(password|passwd|pwd|passcode|pin|api[_ ]?key|secret|token)\b(\s*(?:is|=|:)\s*)(\S+)"),
     r"\1\2[REDACTED]"),
]


def redact_secrets(text: str) -> str:
    for pattern, repl in _SECRET_PATTERNS:
        text = pattern.sub(repl, text)
    return text


class ConversationMemory:
    def create(self, title: str = "New conversation") -> int:
        now = utcnow()
        cur = db.execute("INSERT INTO conversations(title, created_at, updated_at) VALUES (?, ?, ?)",
                         (title[:120], now, now))
        return int(cur.lastrowid)

    def exists(self, conversation_id: int) -> bool:
        return db.query_one("SELECT 1 FROM conversations WHERE id=?", (conversation_id,)) is not None

    def ensure(self, conversation_id: int | None) -> int:
        if conversation_id and self.exists(conversation_id):
            return conversation_id
        return self.create()

    def add_message(self, conversation_id: int, role: str, content: str, *, provider: str | None = None,
                    model: str | None = None, task_id: int | None = None) -> dict:
        now = utcnow()
        clean = redact_secrets(content)
        cur = db.execute(
            "INSERT INTO messages(conversation_id, role, content, provider, model, task_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (conversation_id, role, clean, provider, model, task_id, now),
        )
        db.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now, conversation_id))
        if role == "user":
            conv = db.query_one("SELECT title FROM conversations WHERE id=?", (conversation_id,))
            if conv and conv["title"] == "New conversation":
                title = " ".join(clean.split())[:60] or "New conversation"
                db.execute("UPDATE conversations SET title=? WHERE id=?", (title, conversation_id))
        return self.get_message(int(cur.lastrowid))

    def get_message(self, message_id: int) -> dict:
        return db.query_one("SELECT * FROM messages WHERE id=?", (message_id,)) or {}

    def get_messages(self, conversation_id: int, limit: int = 500) -> list[dict]:
        rows = db.query(
            "SELECT * FROM (SELECT * FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT ?) ORDER BY id",
            (conversation_id, limit),
        )
        return rows

    def context(self, conversation_id: int, limit: int = 20) -> list[dict]:
        """Recent messages formatted for an LLM. System notes (execution results) become user-side notes."""
        if limit <= 0:
            return []
        out = []
        for m in self.get_messages(conversation_id, limit):
            if m["role"] == "system":
                out.append({"role": "user", "content": f"[Execution result] {m['content']}"})
            else:
                out.append({"role": m["role"], "content": m["content"]})
        return out

    def list_conversations(self, limit: int = 100) -> list[dict]:
        return db.query(
            "SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.conversation_id=c.id) AS message_count "
            "FROM conversations c ORDER BY c.updated_at DESC LIMIT ?",
            (limit,),
        )

    def latest_id(self) -> int | None:
        row = db.query_one("SELECT id FROM conversations ORDER BY updated_at DESC LIMIT 1")
        return row["id"] if row else None

    def delete(self, conversation_id: int) -> bool:
        cur = db.execute("DELETE FROM conversations WHERE id=?", (conversation_id,))
        return cur.rowcount > 0

    def clear_all(self) -> int:
        count = db.query_one("SELECT COUNT(*) AS n FROM conversations")["n"]
        db.execute("DELETE FROM messages")
        db.execute("DELETE FROM conversations")
        return int(count)


conversations = ConversationMemory()
