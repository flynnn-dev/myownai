"""WorkflowManager: reusable workflows with triggers, conditions, CRUD & visible watcher."""
from __future__ import annotations

import asyncio
import json
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from ai.provider import ProviderManager
from apps import app_manager
from automation.executor import automation_executor
from automation.monitor import task_monitor
from automation.validator import automation_validator
from database import db, utcnow
from files import file_manager, workspace_guard

VALID_TRIGGERS = frozenset({"manual", "schedule", "app_launch", "file_created", "file_modified", "startup"})


def _loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _hydrate(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    out = dict(row)
    out["enabled"] = bool(out["enabled"])
    out["trigger_config"] = _loads(out.pop("trigger_config_json", "{}"), {})
    out["conditions"] = _loads(out.pop("conditions_json", "[]"), [])
    out["required_permissions"] = _loads(out.pop("required_permissions_json", "[]"), [])
    steps = db.query("SELECT * FROM workflow_steps WHERE workflow_id=? ORDER BY step_order", (out["id"],))
    for s in steps:
        s["params"] = _loads(s.pop("params_json", "{}"), {})
    out["steps"] = steps
    return out


def evaluate_conditions(conditions: list[dict[str, Any]]) -> tuple[bool, str]:
    for c in conditions or []:
        ctype = str(c.get("type") or "").lower()
        if ctype == "file_exists":
            try:
                p = workspace_guard.resolve_approved_path(str(c.get("path") or ""), allow_missing=True)
                if not p.exists():
                    return False, f"Condition failed: file does not exist ({p})"
            except Exception as exc:
                return False, f"Condition failed: {exc}"
        elif ctype == "file_not_exists":
            try:
                p = workspace_guard.resolve_approved_path(str(c.get("path") or ""), allow_missing=True)
                if p.exists():
                    return False, f"Condition failed: file already exists ({p})"
            except Exception as exc:
                return False, f"Condition failed: {exc}"
        elif ctype == "app_running":
            app = str(c.get("app") or "")
            if not app_manager.is_app_running(app):
                return False, f"Condition failed: '{app}' is not running"
        elif ctype == "time_window":
            now_hm = datetime.now().strftime("%H:%M")
            start = str(c.get("start") or "00:00")
            end = str(c.get("end") or "23:59")
            if not (start <= now_hm <= end):
                return False, f"Condition failed: current time {now_hm} outside {start}-{end}"
        elif ctype == "folder_has_matches":
            try:
                found = file_manager.search_files(
                    str(c.get("directory") or ""),
                    extension=c.get("extension"),
                    query=c.get("query"),
                    recursive=False,
                    max_results=5,
                )
                if not found["files"]:
                    return False, f"Condition failed: no matching files in {c.get('directory')}"
            except Exception as exc:
                return False, f"Condition failed: {exc}"
    return True, "All conditions met."


class WorkflowManager:
    def __init__(self) -> None:
        self._stop_ev = threading.Event()
        self._watcher_thread: threading.Thread | None = None
        self._file_mtimes: dict[str, float] = {}

    def list_workflows(self) -> list[dict[str, Any]]:
        rows = db.query("SELECT * FROM workflows ORDER BY id DESC")
        return [_hydrate(r) for r in rows if r]  # type: ignore[misc]

    def get_workflow(self, workflow_id: int) -> dict[str, Any]:
        wf = _hydrate(db.query_one("SELECT * FROM workflows WHERE id=?", (workflow_id,)))
        if not wf:
            raise KeyError(f"Workflow #{workflow_id} not found.")
        return wf

    def create_workflow(
        self,
        *,
        name: str,
        description: str = "",
        trigger_type: str = "manual",
        trigger_config: dict[str, Any] | None = None,
        conditions: list[dict[str, Any]] | None = None,
        steps: list[dict[str, Any]] | None = None,
        enabled: bool = True,
    ) -> dict[str, Any]:
        ttype = (trigger_type or "manual").strip().lower()
        if ttype not in VALID_TRIGGERS:
            raise ValueError(f"Invalid trigger_type '{ttype}'. Allowed: {', '.join(sorted(VALID_TRIGGERS))}.")
        clean_steps = [automation_validator.validate_step(s) for s in (steps or [])]
        if any(not s["valid"] for s in clean_steps):
            bad = next(s["validation_error"] for s in clean_steps if not s["valid"])
            raise ValueError(f"Invalid workflow step: {bad}")
        perms = sorted({f"{s['action_type']}:{s['risk_level']}" for s in clean_steps})
        now = utcnow()
        with db.transaction():
            cur = db.execute(
                "INSERT INTO workflows(name, description, trigger_type, trigger_config_json, conditions_json, "
                "required_permissions_json, enabled, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    name.strip()[:120],
                    description.strip()[:1000],
                    ttype,
                    json.dumps(trigger_config or {}),
                    json.dumps(conditions or []),
                    json.dumps(perms),
                    1 if enabled else 0,
                    now,
                    now,
                ),
            )
            wf_id = int(cur.lastrowid)
            for idx, s in enumerate(clean_steps):
                db.execute(
                    "INSERT INTO workflow_steps(workflow_id, step_order, action_type, params_json, description, risk_level, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (wf_id, idx, s["action_type"], json.dumps(s["params"]), s["description"], s["risk_level"], now),
                )
        wf = self.get_workflow(wf_id)
        db.audit("workflow_created", workflow_id=wf_id, name=wf["name"], trigger=ttype)
        task_monitor.emit_workflow(wf)
        return wf

    def update_workflow(
        self,
        workflow_id: int,
        *,
        name: str | None = None,
        description: str | None = None,
        trigger_type: str | None = None,
        trigger_config: dict[str, Any] | None = None,
        conditions: list[dict[str, Any]] | None = None,
        steps: list[dict[str, Any]] | None = None,
        enabled: bool | None = None,
    ) -> dict[str, Any]:
        existing = self.get_workflow(workflow_id)
        new_t = (trigger_type or existing["trigger_type"]).strip().lower()
        if new_t not in VALID_TRIGGERS:
            raise ValueError(f"Invalid trigger_type '{new_t}'.")
        now = utcnow()
        with db.transaction():
            db.execute(
                "UPDATE workflows SET name=?, description=?, trigger_type=?, trigger_config_json=?, "
                "conditions_json=?, enabled=?, updated_at=? WHERE id=?",
                (
                    (name if name is not None else existing["name"]).strip()[:120],
                    (description if description is not None else existing["description"]).strip()[:1000],
                    new_t,
                    json.dumps(trigger_config if trigger_config is not None else existing["trigger_config"]),
                    json.dumps(conditions if conditions is not None else existing["conditions"]),
                    1 if (enabled if enabled is not None else existing["enabled"]) else 0,
                    now,
                    workflow_id,
                ),
            )
            if steps is not None:
                clean_steps = [automation_validator.validate_step(s) for s in steps]
                if any(not s["valid"] for s in clean_steps):
                    bad = next(s["validation_error"] for s in clean_steps if not s["valid"])
                    raise ValueError(f"Invalid workflow step: {bad}")
                db.execute("DELETE FROM workflow_steps WHERE workflow_id=?", (workflow_id,))
                for idx, s in enumerate(clean_steps):
                    db.execute(
                        "INSERT INTO workflow_steps(workflow_id, step_order, action_type, params_json, description, risk_level, created_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (workflow_id, idx, s["action_type"], json.dumps(s["params"]), s["description"], s["risk_level"], now),
                    )
        wf = self.get_workflow(workflow_id)
        task_monitor.emit_workflow(wf)
        return wf

    def delete_workflow(self, workflow_id: int) -> bool:
        cur = db.execute("DELETE FROM workflows WHERE id=?", (workflow_id,))
        if cur.rowcount == 0:
            raise KeyError(f"Workflow #{workflow_id} not found.")
        db.audit("workflow_deleted", workflow_id=workflow_id)
        return True

    async def run_workflow(
        self,
        workflow_id: int,
        manager: ProviderManager | None = None,
        *,
        auto_approve_low: bool = False,
        approve_high_risk: bool = False,
        background: bool = True,
    ) -> dict[str, Any]:
        wf = self.get_workflow(workflow_id)
        ok, reason = evaluate_conditions(wf.get("conditions") or [])
        if not ok:
            return {"executed": False, "reason": reason, "workflow": wf}

        step_specs = [
            {"action_type": s["action_type"], "params": s["params"], "description": s["description"]}
            for s in wf.get("steps") or []
        ]
        task = await automation_executor.create_task_from_instruction(
            manager,
            f"Workflow: {wf['name']}",
            steps_override=step_specs,
        )
        now = utcnow()
        db.execute(
            "UPDATE workflows SET last_run_at=?, run_count=run_count+1, updated_at=? WHERE id=?",
            (now, now, workflow_id),
        )
        if task["risk_level"] == "LOW" and auto_approve_low:
            task = automation_executor.approve_and_run(
                task["id"],
                approve_high_risk=approve_high_risk,
                trigger_source=f"workflow:{workflow_id}",
                workflow_id=workflow_id,
                background=background,
            )
        task_monitor.emit_workflow(self.get_workflow(workflow_id))
        return {"executed": True, "task": task, "workflow": self.get_workflow(workflow_id)}

    def start_watcher(self) -> None:
        if self._watcher_thread and self._watcher_thread.is_alive():
            return
        self._stop_ev.clear()
        self._watcher_thread = threading.Thread(target=self._watch_loop, daemon=True)
        self._watcher_thread.start()

    def stop_watcher(self) -> None:
        self._stop_ev.set()

    def _watch_loop(self) -> None:
        while not self._stop_ev.is_set():
            try:
                for wf in self.list_workflows():
                    if not wf["enabled"] or wf["trigger_type"] not in ("file_created", "file_modified"):
                        continue
                    target = str(wf.get("trigger_config", {}).get("path") or "").strip()
                    if not target:
                        continue
                    try:
                        p = workspace_guard.resolve_approved_path(target, allow_missing=True)
                        if not p.exists():
                            continue
                        mtime = p.stat().st_mtime
                    except Exception:
                        continue
                    key = f"{wf['id']}:{p}"
                    prev = self._file_mtimes.get(key)
                    self._file_mtimes[key] = mtime
                    if prev is None:
                        continue
                    if (wf["trigger_type"] == "file_modified" and mtime > prev) or (
                        wf["trigger_type"] == "file_created" and mtime > prev
                    ):
                        # Queue as AWAITING_APPROVAL so no hidden background mutation runs silently
                        asyncio.run(self.run_workflow(wf["id"], None, auto_approve_low=False))
            except Exception:
                pass
            self._stop_ev.wait(5.0)


workflow_manager = WorkflowManager()
