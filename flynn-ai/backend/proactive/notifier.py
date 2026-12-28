"""NotificationManager: persists, filters, suppresses quiet-hours alerts, and broadcasts via WS."""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from agent.task_manager import ws_hub
from database import db, utcnow
from proactive.preferences import PRIORITY_ORDER, get_preferences, is_in_quiet_hours


def _hydrate(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    out = dict(row)
    out["read"] = bool(out.get("read"))
    out["dismissed"] = bool(out.get("dismissed"))
    out["suppressed_quiet"] = bool(out.get("suppressed_quiet"))
    try:
        out["payload"] = json.loads(out.pop("payload_json", "{}") or "{}")
    except Exception:
        out["payload"] = {}
    return out


class NotificationManager:
    def emit(
        self,
        *,
        source: str,
        category: str,
        title: str,
        message: str,
        priority: str = "normal",
        payload: dict[str, Any] | None = None,
        now_dt: datetime | None = None,
    ) -> dict[str, Any] | None:
        prefs = get_preferences()
        if not prefs.get("enabled", True):
            return None
        if not prefs.get("sources", {}).get(source, True):
            return None
        prio = priority if priority in PRIORITY_ORDER else "normal"
        # Apply custom user rules if any match.
        for rule in prefs.get("rules") or []:
            if not rule.get("enabled"):
                continue
            if rule.get("source") == source:
                needle = str(rule.get("message_contains") or "").lower()
                if not needle or needle in f"{title} {message}".lower():
                    prio = rule.get("priority", prio)

        if PRIORITY_ORDER.get(prio, 1) < PRIORITY_ORDER.get(str(prefs.get("min_priority", "low")), 0):
            return None

        quiet = is_in_quiet_hours(prefs, now_dt=now_dt) and prio != "critical"
        uid = f"ntf_{uuid.uuid4().hex[:12]}"
        cur = db.execute(
            "INSERT INTO notifications(notif_uid, source, category, priority, title, message, payload_json, read, dismissed, suppressed_quiet, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)",
            (uid, source[:60], category[:60], prio, title[:180], message[:1500], json.dumps(payload or {}, default=str)[:4000], 1 if quiet else 0, utcnow()),
        )
        item = _hydrate(db.query_one("SELECT * FROM notifications WHERE id=?", (cur.lastrowid,)))
        if item and not quiet:
            ws_hub.broadcast_sync("notification_created", {"notification": item})
        return item

    def list_notifications(self, *, unread_only: bool = False, limit: int = 50) -> list[dict[str, Any]]:
        if unread_only:
            rows = db.query("SELECT * FROM notifications WHERE read=0 AND dismissed=0 ORDER BY id DESC LIMIT ?", (max(1, min(limit, 200)),))
        else:
            rows = db.query("SELECT * FROM notifications WHERE dismissed=0 ORDER BY id DESC LIMIT ?", (max(1, min(limit, 200)),))
        return [_hydrate(r) for r in rows if r]  # type: ignore[misc]

    def unread_count(self) -> int:
        row = db.query_one("SELECT COUNT(*) AS c FROM notifications WHERE read=0 AND dismissed=0 AND suppressed_quiet=0")
        return int(row["c"]) if row else 0

    def mark_read(self, *, notification_id: int | None = None, all_items: bool = False) -> int:
        if all_items:
            cur = db.execute("UPDATE notifications SET read=1 WHERE read=0")
            return int(cur.rowcount or 0)
        if notification_id is not None:
            cur = db.execute("UPDATE notifications SET read=1 WHERE id=?", (notification_id,))
            return int(cur.rowcount or 0)
        return 0

    def delete(self, notification_id: int) -> bool:
        cur = db.execute("DELETE FROM notifications WHERE id=?", (notification_id,))
        return cur.rowcount > 0


notification_manager = NotificationManager()
