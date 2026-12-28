"""Persistent visual observation memory (SQLite)."""
from __future__ import annotations

import json

from database import db, utcnow

_MAX_RETAINED_IMAGES = 25


def save_observation(
    *,
    source: str,
    context: dict,
    summary: str,
    task_id: int | None = None,
    step_id: int | None = None,
    retain_image: bool = True,
) -> dict:
    active = context.get("active_window") or {}
    shot = context.get("screenshot") or {}
    screen = context.get("screen") or {}
    elements = context.get("elements") or []
    now = utcnow()
    cur = db.execute(
        "INSERT INTO observations(task_id, step_id, source, active_app, window_title, screen_width, screen_height, "
        "image_width, image_height, elements_json, summary, image_b64, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            task_id,
            step_id,
            source,
            active.get("process") or active.get("class_name") or "",
            active.get("title") or "",
            screen.get("width"),
            screen.get("height"),
            shot.get("image_width"),
            shot.get("image_height"),
            json.dumps(elements[:45]),
            summary[:2000],
            shot.get("image") if retain_image and shot.get("image") else None,
            now,
        ),
    )
    obs_id = int(cur.lastrowid)
    # Keep only the latest N screenshots in SQLite to prevent unbounded growth.
    db.execute(
        "UPDATE observations SET image_b64=NULL WHERE image_b64 IS NOT NULL AND id NOT IN "
        "(SELECT id FROM observations WHERE image_b64 IS NOT NULL ORDER BY id DESC LIMIT ?)",
        (_MAX_RETAINED_IMAGES,),
    )
    return get_observation(obs_id) or {}


def _parse_obs(row: dict | None) -> dict | None:
    if not row:
        return None
    out = dict(row)
    try:
        out["elements"] = json.loads(out.pop("elements_json", "[]"))
    except (TypeError, json.JSONDecodeError):
        out["elements"] = []
    return out


def get_observation(obs_id: int) -> dict | None:
    return _parse_obs(db.query_one("SELECT * FROM observations WHERE id=?", (obs_id,)))


def list_observations(*, task_id: int | None = None, limit: int = 20) -> list[dict]:
    if task_id is not None:
        rows = db.query(
            "SELECT id, task_id, step_id, source, active_app, window_title, screen_width, screen_height, "
            "image_width, image_height, elements_json, summary, created_at FROM observations "
            "WHERE task_id=? ORDER BY id DESC LIMIT ?",
            (task_id, limit),
        )
    else:
        rows = db.query(
            "SELECT id, task_id, step_id, source, active_app, window_title, screen_width, screen_height, "
            "image_width, image_height, elements_json, summary, created_at FROM observations "
            "ORDER BY id DESC LIMIT ?",
            (limit,),
        )
    return [o for o in (_parse_obs(r) for r in rows) if o]
