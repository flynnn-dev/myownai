"""Notification preferences, quiet hours, priority filtering & explicit user rules."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from config import config
from database import db, utcnow

PRIORITY_ORDER = {"low": 0, "normal": 1, "high": 2, "critical": 3}

DEFAULT_NOTIFICATION_PREFS: dict[str, Any] = {
    "enabled": True,
    "quiet_hours_enabled": False,
    "quiet_start": "22:00",
    "quiet_end": "07:00",
    "timezone": config.automation_timezone or "UTC",
    "min_priority": "low",
    "sources": {
        "automation_failure": True,
        "scheduled_task_result": True,
        "app_crash": True,
        "build_failure": True,
        "reminder": True,
        "long_running_process": True,
        "folder_change": False,
    },
    "watched_apps": [],
    "watched_folders": [],
    "long_process_threshold_s": 120,
    "rules": [],
}


def get_preferences() -> dict[str, Any]:
    out = dict(DEFAULT_NOTIFICATION_PREFS)
    out["sources"] = dict(DEFAULT_NOTIFICATION_PREFS["sources"])
    for row in db.query("SELECT key, value_json FROM notification_preferences"):
        try:
            val = json.loads(row["value_json"])
        except Exception:
            val = row["value_json"]
        if row["key"] == "sources" and isinstance(val, dict):
            out["sources"] = {**out["sources"], **val}
        elif row["key"] in out:
            out[row["key"]] = val
    return out


def update_preferences(updates: dict[str, Any]) -> dict[str, Any]:
    current = get_preferences()
    now = utcnow()
    for key, val in updates.items():
        if key not in DEFAULT_NOTIFICATION_PREFS or val is None:
            continue
        if key == "sources" and isinstance(val, dict):
            merged = {**current["sources"], **{k: bool(v) for k, v in val.items() if k in DEFAULT_NOTIFICATION_PREFS["sources"]}}
            db.execute(
                "INSERT INTO notification_preferences(key, value_json, updated_at) VALUES ('sources', ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at",
                (json.dumps(merged), now),
            )
            continue
        if key == "watched_folders" and isinstance(val, list):
            from files import workspace_guard

            safe_folders = []
            for p in val[:20]:
                rp = workspace_guard.validate_path(str(p))
                safe_folders.append(str(rp))
            val = safe_folders
        db.execute(
            "INSERT INTO notification_preferences(key, value_json, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at",
            (key, json.dumps(val), now),
        )
    return get_preferences()


def add_rule(rule: dict[str, Any]) -> dict[str, Any]:
    prefs = get_preferences()
    rules = list(prefs.get("rules") or [])
    item = {
        "id": f"rule_{len(rules) + 1}_{int(datetime.now().timestamp())}",
        "name": str(rule.get("name") or "Custom rule")[:100],
        "source": str(rule.get("source") or "automation_failure"),
        "priority": str(rule.get("priority") or "normal") if rule.get("priority") in PRIORITY_ORDER else "normal",
        "enabled": bool(rule.get("enabled", True)),
        "message_contains": str(rule.get("message_contains") or "")[:120],
    }
    rules.append(item)
    update_preferences({"rules": rules[:30]})
    return item


def is_in_quiet_hours(prefs: dict[str, Any], *, now_dt: datetime | None = None) -> bool:
    if not prefs.get("quiet_hours_enabled"):
        return False
    try:
        tz = ZoneInfo(str(prefs.get("timezone") or "UTC"))
    except Exception:
        tz = ZoneInfo("UTC")
    cur = now_dt.astimezone(tz) if now_dt else datetime.now(tz)
    cur_m = cur.hour * 60 + cur.minute
    try:
        sh, sm = (int(x) for x in str(prefs.get("quiet_start", "22:00")).split(":")[:2])
        eh, em = (int(x) for x in str(prefs.get("quiet_end", "07:00")).split(":")[:2])
    except Exception:
        return False
    start_m = sh * 60 + sm
    end_m = eh * 60 + em
    if start_m == end_m:
        return False
    if start_m < end_m:
        return start_m <= cur_m < end_m
    # Wraps past midnight (e.g. 22:00 -> 07:00)
    return cur_m >= start_m or cur_m < end_m
