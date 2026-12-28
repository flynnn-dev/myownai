"""TaskScheduler: timezone-aware persistent SQLite scheduler with duplicate-run prevention."""
from __future__ import annotations

import asyncio
import calendar
import json
import threading
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from automation.executor import automation_executor
from automation.monitor import task_monitor
from automation.workflow_manager import workflow_manager
from config import config
from database import db, utcnow

VALID_SCHEDULES = frozenset({"once", "daily", "weekly", "monthly", "custom_interval"})


def _tz(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo((name or config.automation_timezone or "UTC").strip())
    except Exception:
        return ZoneInfo("UTC")


def compute_next_run(
    schedule_type: str,
    schedule_config: dict[str, Any],
    tz_name: str,
    *,
    now_utc: datetime | None = None,
) -> str | None:
    now = now_utc or datetime.now(timezone.utc)
    tz = _tz(tz_name)
    local_now = now.astimezone(tz)
    stype = (schedule_type or "daily").lower()

    if stype == "once":
        raw_at = str(schedule_config.get("run_at") or "").strip()
        if not raw_at:
            return (now + timedelta(minutes=1)).isoformat(timespec="seconds")
        dt = datetime.fromisoformat(raw_at.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz)
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds")

    hour = max(0, min(23, int(schedule_config.get("hour", 8))))
    minute = max(0, min(59, int(schedule_config.get("minute", 0))))

    if stype == "daily":
        candidate = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= local_now:
            candidate += timedelta(days=1)
        return candidate.astimezone(timezone.utc).isoformat(timespec="seconds")

    if stype == "weekly":
        weekday = int(schedule_config.get("weekday", 0)) % 7  # 0=Monday..6=Sunday
        days_ahead = (weekday - local_now.weekday()) % 7
        candidate = (local_now + timedelta(days=days_ahead)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= local_now:
            candidate += timedelta(days=7)
        return candidate.astimezone(timezone.utc).isoformat(timespec="seconds")

    if stype == "monthly":
        day = max(1, min(31, int(schedule_config.get("day", 1))))
        max_day = calendar.monthrange(local_now.year, local_now.month)[1]
        candidate = local_now.replace(day=min(day, max_day), hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= local_now:
            yr = local_now.year + (1 if local_now.month == 12 else 0)
            mo = 1 if local_now.month == 12 else local_now.month + 1
            max_day = calendar.monthrange(yr, mo)[1]
            candidate = candidate.replace(year=yr, month=mo, day=min(day, max_day))
        return candidate.astimezone(timezone.utc).isoformat(timespec="seconds")

    if stype == "custom_interval":
        interval_min = max(1, int(schedule_config.get("interval_minutes", 60)))
        return (now + timedelta(minutes=interval_min)).isoformat(timespec="seconds")

    raise ValueError(f"Unsupported schedule_type '{schedule_type}'.")


def _hydrate(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    out = dict(row)
    out["requires_approval"] = bool(out["requires_approval"])
    raw = out.pop("schedule_config_json", "{}")
    try:
        out["schedule_config"] = json.loads(raw) if raw else {}
    except Exception:
        out["schedule_config"] = {}
    return out


class TaskScheduler:
    def __init__(self) -> None:
        self._stop_ev = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def list_tasks(self) -> list[dict[str, Any]]:
        rows = db.query("SELECT * FROM scheduled_tasks ORDER BY id DESC")
        return [_hydrate(r) for r in rows if r]  # type: ignore[misc]

    def get_task(self, task_id: int) -> dict[str, Any]:
        rec = _hydrate(db.query_one("SELECT * FROM scheduled_tasks WHERE id=?", (task_id,)))
        if not rec:
            raise KeyError(f"Scheduled task #{task_id} not found.")
        return rec

    def create_task(
        self,
        *,
        name: str,
        description: str = "",
        schedule_type: str = "daily",
        schedule_config: dict[str, Any] | None = None,
        timezone_name: str | None = None,
        target_type: str = "automation",
        target_id: int | None = None,
        instruction: str = "",
        requires_approval: bool = True,
    ) -> dict[str, Any]:
        stype = (schedule_type or "daily").lower()
        if stype not in VALID_SCHEDULES:
            raise ValueError(f"Invalid schedule_type '{stype}'. Allowed: {', '.join(sorted(VALID_SCHEDULES))}.")
        tz_str = (timezone_name or config.automation_timezone or "UTC").strip()
        # Validate timezone cleanly
        ZoneInfo(tz_str)
        cfg = schedule_config or {}
        next_run = compute_next_run(stype, cfg, tz_str)
        now = utcnow()
        cur = db.execute(
            "INSERT INTO scheduled_tasks(name, description, schedule_type, schedule_config_json, timezone, "
            "target_type, target_id, instruction, status, requires_approval, next_run_at, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?)",
            (
                name.strip()[:120],
                description.strip()[:1000],
                stype,
                json.dumps(cfg),
                tz_str,
                target_type,
                target_id,
                instruction[:2000],
                1 if requires_approval else 0,
                next_run,
                now,
                now,
            ),
        )
        rec = self.get_task(int(cur.lastrowid))
        db.audit("scheduler_task_created", scheduled_task_id=rec["id"], type=stype, tz=tz_str, next_run=next_run)
        task_monitor.emit_scheduler(rec)
        return rec

    def update_task(self, task_id: int, **updates: Any) -> dict[str, Any]:
        cur_rec = self.get_task(task_id)
        stype = str(updates.get("schedule_type") or cur_rec["schedule_type"]).lower()
        if stype not in VALID_SCHEDULES:
            raise ValueError(f"Invalid schedule_type '{stype}'.")
        tz_str = str(updates.get("timezone_name") or updates.get("timezone") or cur_rec["timezone"]).strip()
        ZoneInfo(tz_str)
        cfg = updates.get("schedule_config") if updates.get("schedule_config") is not None else cur_rec["schedule_config"]
        status = str(updates.get("status") or cur_rec["status"]).lower()
        if status not in ("active", "paused", "cancelled", "completed"):
            raise ValueError(f"Invalid status '{status}'.")
        next_run = compute_next_run(stype, cfg, tz_str) if status == "active" else cur_rec["next_run_at"]
        db.execute(
            "UPDATE scheduled_tasks SET name=?, description=?, schedule_type=?, schedule_config_json=?, "
            "timezone=?, instruction=?, status=?, requires_approval=?, next_run_at=?, updated_at=? WHERE id=?",
            (
                str(updates.get("name") if updates.get("name") is not None else cur_rec["name"])[:120],
                str(updates.get("description") if updates.get("description") is not None else cur_rec["description"])[:1000],
                stype,
                json.dumps(cfg),
                tz_str,
                str(updates.get("instruction") if updates.get("instruction") is not None else cur_rec["instruction"])[:2000],
                status,
                1 if (updates.get("requires_approval") if updates.get("requires_approval") is not None else cur_rec["requires_approval"]) else 0,
                next_run,
                utcnow(),
                task_id,
            ),
        )
        rec = self.get_task(task_id)
        task_monitor.emit_scheduler(rec)
        return rec

    def delete_task(self, task_id: int) -> bool:
        cur = db.execute("DELETE FROM scheduled_tasks WHERE id=?", (task_id,))
        if cur.rowcount == 0:
            raise KeyError(f"Scheduled task #{task_id} not found.")
        db.audit("scheduler_task_deleted", scheduled_task_id=task_id)
        return True

    def execute_due_task(self, task_id: int, *, run_key: str | None = None) -> dict[str, Any]:
        """Execute a scheduled task exactly once per run_key, honoring approval requirements."""
        with self._lock:
            rec = self.get_task(task_id)
            effective_key = run_key or rec.get("next_run_at") or utcnow()[:16]
            if rec.get("last_run_key") == effective_key:
                return {"skipped": True, "reason": "Duplicate execution prevented.", "schedule": rec}

            result_msg = ""
            if rec["target_type"] == "workflow" and rec.get("target_id"):
                wf_res = asyncio.run(
                    workflow_manager.run_workflow(int(rec["target_id"]), None, auto_approve_low=not rec["requires_approval"])
                )
                result_msg = f"Triggered workflow #{rec['target_id']} (executed={wf_res.get('executed')})."
            else:
                auto_task = asyncio.run(
                    automation_executor.create_task_from_instruction(
                        None,
                        rec["instruction"] or rec["name"],
                    )
                )
                # Sensitive/risky scheduled actions NEVER auto-execute without approval
                if not rec["requires_approval"] and auto_task["risk_level"] == "LOW":
                    automation_executor.approve_and_run(
                        auto_task["id"],
                        trigger_source=f"schedule:{task_id}",
                        scheduled_task_id=task_id,
                        background=True,
                    )
                    result_msg = f"Auto-started LOW-risk task #{auto_task['id']}."
                else:
                    result_msg = f"Queued task #{auto_task['id']} as AWAITING_APPROVAL (risk={auto_task['risk_level']})."

            now = utcnow()
            new_status = "completed" if rec["schedule_type"] == "once" else rec["status"]
            next_run = None if rec["schedule_type"] == "once" else compute_next_run(
                rec["schedule_type"], rec["schedule_config"], rec["timezone"]
            )
            db.execute(
                "UPDATE scheduled_tasks SET last_run_at=?, last_run_key=?, next_run_at=?, run_count=run_count+1, "
                "last_result=?, status=?, updated_at=? WHERE id=?",
                (now, effective_key, next_run, result_msg, new_status, now, task_id),
            )
            updated = self.get_task(task_id)
            db.audit("scheduler_task_fired", scheduled_task_id=task_id, run_key=effective_key, result=result_msg)
            task_monitor.emit_scheduler(updated)
            return {"skipped": False, "result": result_msg, "schedule": updated}

    def tick_once(self) -> int:
        now_utc = datetime.now(timezone.utc)
        fired = 0
        for rec in self.list_tasks():
            if rec["status"] != "active" or not rec.get("next_run_at"):
                continue
            try:
                due = datetime.fromisoformat(str(rec["next_run_at"]).replace("Z", "+00:00"))
                if due.tzinfo is None:
                    due = due.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if due <= now_utc:
                try:
                    out = self.execute_due_task(rec["id"], run_key=rec["next_run_at"])
                    if not out.get("skipped"):
                        fired += 1
                except Exception:
                    continue
        return fired

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_ev.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_ev.set()

    def _loop(self) -> None:
        while not self._stop_ev.is_set():
            try:
                self.tick_once()
            except Exception:
                pass
            self._stop_ev.wait(10.0)


task_scheduler = TaskScheduler()
