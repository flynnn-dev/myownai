"""Autonomous Software Engineering Agent orchestrating plan -> approve -> build -> validate -> report."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import threading
from typing import Any

from agent.task_manager import ws_hub
from ai.provider import ProviderManager
from database import db, utcnow
from developer import code_editor, code_generator, debugger, planner, project_analyzer, project_memory, test_runner
from terminal.command_manager import command_manager
from workspace.manager import workspace_manager

log = logging.getLogger("flynn.developer.agent")


def _compute_plan_hash(plan_data: dict[str, Any]) -> str:
    payload = json.dumps(
        {
            "files": [
                {"rel_path": f.get("rel_path"), "change_type": f.get("change_type")}
                for f in (plan_data.get("proposed_files") or [])
            ],
            "commands": [c.get("argv") for c in (plan_data.get("proposed_commands") or [])],
            "stack": plan_data.get("stack"),
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def _hydrate_task(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    out = dict(row)
    out["requires_approval"] = bool(out["requires_approval"])
    out["approved"] = bool(out["approved"])
    for col, target, default in (
        ("plan_json", "plan", {}),
        ("proposed_changes_json", "proposed_changes", []),
        ("steps_json", "steps", []),
        ("questions_json", "questions", []),
        ("report_json", "report", {}),
    ):
        raw = out.pop(col, None)
        try:
            out[target] = json.loads(raw) if raw else default
        except Exception:
            out[target] = default
    return out


class DeveloperAgent:
    def __init__(self) -> None:
        self._cancel_flags: dict[int, threading.Event] = {}
        self._active_cmds: dict[int, str] = {}

    def _emit(self, task_id: int) -> None:
        task = self.get_task(task_id)
        if task:
            ws_hub.broadcast_sync("dev_task_updated", {"dev_task": task})

    def get_task(self, task_id: int) -> dict[str, Any] | None:
        return _hydrate_task(db.query_one("SELECT * FROM development_tasks WHERE id=?", (task_id,)))

    def list_tasks(self, project_id: int | None = None, limit: int = 25) -> list[dict[str, Any]]:
        if project_id is not None:
            rows = db.query(
                "SELECT * FROM development_tasks WHERE project_id=? ORDER BY id DESC LIMIT ?",
                (project_id, limit),
            )
        else:
            rows = db.query("SELECT * FROM development_tasks ORDER BY id DESC LIMIT ?", (limit,))
        return [_hydrate_task(r) for r in rows if r]  # type: ignore[misc]

    async def create_task(
        self,
        manager: ProviderManager | None,
        *,
        objective: str,
        project_id: int | None = None,
        task_type: str = "feature",
        conversation_id: int | None = None,
    ) -> dict[str, Any]:
        proj = workspace_manager.get_project(project_id) if project_id else None
        arch = project_memory.get_architecture(project_id) if project_id else None
        toolchain = workspace_manager.detect_toolchain(force=False)

        plan_data = await planner.create_engineering_plan(
            manager,
            objective=objective,
            project=proj,
            architecture=arch,
            toolchain=toolchain,
        )
        steps = [
            {"index": i, "title": str(s.get("title") or f"Step {i + 1}"), "detail": str(s.get("detail") or ""), "status": "PENDING"}
            for i, s in enumerate(plan_data.get("steps") or [])
        ]
        proposed_files = plan_data.get("proposed_files") or []
        approved_hash = _compute_plan_hash(plan_data)
        now = utcnow()
        cur = db.execute(
            "INSERT INTO development_tasks(project_id, conversation_id, objective, task_type, status, "
            "plan_json, proposed_changes_json, steps_json, questions_json, report_json, "
            "requires_approval, approved, approved_hash, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, 'WAITING_APPROVAL', ?, ?, ?, ?, '{}', 1, 0, ?, ?, ?)",
            (
                project_id,
                conversation_id,
                objective[:3000],
                task_type,
                json.dumps(plan_data),
                json.dumps([{"rel_path": f.get("rel_path"), "change_type": f.get("change_type"), "summary": f.get("summary", "")} for f in proposed_files]),
                json.dumps(steps),
                json.dumps(plan_data.get("questions") or []),
                approved_hash,
                now,
                now,
            ),
        )
        task_id = int(cur.lastrowid)
        db.audit("dev_task_planned", task_id=task_id, project_id=project_id, files=len(proposed_files))
        self._emit(task_id)
        return self.get_task(task_id) or {}

    def cancel_task(self, task_id: int) -> dict[str, Any]:
        task = self.get_task(task_id)
        if not task:
            raise KeyError(f"Development task #{task_id} not found.")
        flag = self._cancel_flags.get(task_id)
        if flag:
            flag.set()
        cid = self._active_cmds.get(task_id)
        if cid:
            try:
                command_manager.cancel(cid)
            except Exception:
                pass
        if task["status"] not in ("COMPLETED", "FAILED", "CANCELLED"):
            db.execute(
                "UPDATE development_tasks SET status='CANCELLED', error='Cancelled by user', updated_at=? WHERE id=?",
                (utcnow(), task_id),
            )
            db.audit("dev_task_cancelled", task_id=task_id)
            self._emit(task_id)
        return self.get_task(task_id) or {}

    async def approve_and_execute(
        self,
        manager: ProviderManager | None,
        task_id: int,
        *,
        approve_commands: bool = False,
        background: bool = True,
    ) -> dict[str, Any]:
        task = self.get_task(task_id)
        if not task:
            raise KeyError(f"Development task #{task_id} not found.")
        if task["status"] != "WAITING_APPROVAL":
            raise ValueError(f"Task #{task_id} is in state '{task['status']}' and cannot be approved.")

        expected_hash = _compute_plan_hash(task["plan"])
        if task.get("approved_hash") and expected_hash != task["approved_hash"]:
            raise PermissionError("Task plan changed after planning. Re-plan before approving.")

        cancel_ev = threading.Event()
        self._cancel_flags[task_id] = cancel_ev
        db.execute(
            "UPDATE development_tasks SET status='EXECUTING', approved=1, updated_at=? WHERE id=?",
            (utcnow(), task_id),
        )
        db.audit("dev_task_approved", task_id=task_id, approve_commands=approve_commands)
        self._emit(task_id)

        coro = self._run_task(manager, task_id, approve_commands=approve_commands, cancel_ev=cancel_ev)
        if background:
            asyncio.create_task(coro)
            return self.get_task(task_id) or {}
        await coro
        return self.get_task(task_id) or {}

    async def _run_task(
        self,
        manager: ProviderManager | None,
        task_id: int,
        *,
        approve_commands: bool,
        cancel_ev: threading.Event,
    ) -> None:
        task = self.get_task(task_id)
        if not task:
            return
        plan_data = task["plan"]
        steps = list(task["steps"])
        project_id = task.get("project_id")
        files_created: list[str] = []
        files_modified: list[str] = []
        commands_executed: list[dict[str, Any]] = []
        deps_installed: list[str] = []
        tests_performed: list[dict[str, Any]] = []
        remaining_issues: list[str] = []

        def _mark_step(idx: int, status: str) -> None:
            if 0 <= idx < len(steps):
                steps[idx]["status"] = status
                db.execute(
                    "UPDATE development_tasks SET steps_json=?, updated_at=? WHERE id=?",
                    (json.dumps(steps), utcnow(), task_id),
                )
                self._emit(task_id)

        try:
            # 1. Ensure registered workspace exists
            _mark_step(0, "EXECUTING")
            if not project_id:
                proj_name = str(plan_data.get("project_name") or "FLYNN Project").strip()
                stack = str(plan_data.get("stack") or "react-ts-tailwind").strip()
                proposed = plan_data.get("proposed_files") or []
                pre_files = {
                    str(f["rel_path"]): str(f["content"])
                    for f in proposed
                    if f.get("rel_path") and f.get("content") is not None
                }
                proj = workspace_manager.create_project(
                    proj_name,
                    stack=stack,
                    description=task["objective"][:500],
                    files=pre_files if pre_files else None,
                    initialize_git=True,
                )
                project_id = int(proj["id"])
                if pre_files:
                    files_created.extend(sorted(pre_files.keys()))
                db.execute(
                    "UPDATE development_tasks SET project_id=?, updated_at=? WHERE id=?",
                    (project_id, utcnow(), task_id),
                )
            else:
                proj = workspace_manager.get_project(int(project_id))
            _mark_step(0, "COMPLETED")

            if cancel_ev.is_set():
                raise asyncio.CancelledError()

            # 2. Generate/apply any proposed files not yet written
            if len(steps) > 1:
                _mark_step(1, "EXECUTING")
            for spec in (plan_data.get("proposed_files") or []):
                if cancel_ev.is_set():
                    raise asyncio.CancelledError()
                rel = str(spec.get("rel_path") or "").strip()
                if not rel or rel in files_created:
                    continue
                content = spec.get("content")
                if content is None:
                    gen, err = await code_generator.generate_file_content(
                        manager,
                        rel_path=rel,
                        objective=task["objective"],
                        summary=str(spec.get("summary") or ""),
                    )
                    if err or gen is None:
                        remaining_issues.append(f"Skipped '{rel}': {err or 'generation failed'}")
                        continue
                    spec = {**spec, "content": gen}
                res = code_editor.apply_file_change(int(project_id), spec, task_id=task_id, checkpoint=True)
                if res["change_type"] == "create":
                    files_created.append(res["rel_path"])
                else:
                    files_modified.append(res["rel_path"])
            if len(steps) > 1:
                _mark_step(1, "COMPLETED")

            if cancel_ev.is_set():
                raise asyncio.CancelledError()

            # 3. Run approved proposed commands
            if approve_commands:
                for cmd_spec in (plan_data.get("proposed_commands") or []):
                    if cancel_ev.is_set():
                        raise asyncio.CancelledError()
                    argv = cmd_spec.get("argv")
                    if not isinstance(argv, list) or not argv:
                        continue
                    try:
                        rec = await asyncio.to_thread(
                            command_manager.execute,
                            int(project_id),
                            argv,
                            approved=True,
                            task_id=task_id,
                        )
                        commands_executed.append({
                            "command": rec.get("command_display"),
                            "status": rec.get("status"),
                            "exit_code": rec.get("exit_code"),
                            "duration_ms": rec.get("duration_ms"),
                        })
                        if rec.get("status") == "completed" and len(argv) >= 2 and argv[0] in ("npm", "pnpm", "pip", "composer") and argv[1] in ("install", "ci"):
                            deps_installed.append(" ".join(argv))
                        if rec.get("status") != "completed":
                            err_text = (rec.get("stderr") or rec.get("stdout") or "")[:3000]
                            remaining_issues.append(f"Command '{' '.join(argv)}' finished with status={rec.get('status')} exit={rec.get('exit_code')}.")
                            await debugger.diagnose_error(
                                manager,
                                int(project_id),
                                error_text=err_text,
                                objective=f"Diagnose failure from {' '.join(argv)}",
                                task_id=task_id,
                            )
                    except Exception as exc:
                        remaining_issues.append(f"Command '{' '.join(argv)}' skipped: {exc}")
            elif plan_data.get("proposed_commands"):
                remaining_issues.append(
                    "Proposed dependency/build commands were NOT run because approve_commands=false. "
                    "Approve and run them in Terminal Monitor or Testing Center."
                )

            # 4. Run validation & tests
            db.execute("UPDATE development_tasks SET status='VERIFYING', updated_at=? WHERE id=?", (utcnow(), task_id))
            self._emit(task_id)
            tr = await asyncio.to_thread(test_runner.run_project_tests, int(project_id), scope="all", task_id=task_id)
            tests_performed = [
                {"framework": r["framework"], "status": r["status"], "summary": r["summary"]}
                for r in tr.get("results") or []
            ]
            if tr.get("overall_status") == "failed":
                remaining_issues.append("One or more tests/build validations failed. Check Debugging History & Testing Center.")

            await project_analyzer.analyze_project(manager, int(project_id))

            # Build accurate run instructions based on stack
            run_instructions = []
            if (workspace_manager.project_root(int(project_id)) / "package.json").is_file():
                run_instructions = [
                    f"cd \"{proj['path']}\"",
                    "npm install",
                    "npm run dev",
                ]
            elif (workspace_manager.project_root(int(project_id)) / "requirements.txt").is_file():
                run_instructions = [
                    f"cd \"{proj['path']}\"",
                    "python -m venv .venv",
                    ".\\.venv\\Scripts\\pip install -r requirements.txt",
                ]
            else:
                run_instructions = [f"cd \"{proj['path']}\""]

            for i, s in enumerate(steps):
                if s["status"] in ("PENDING", "EXECUTING"):
                    steps[i]["status"] = "COMPLETED"

            report = {
                "project_id": project_id,
                "project_name": proj["name"],
                "project_path": proj["path"],
                "files_created": files_created,
                "files_modified": files_modified,
                "dependencies_installed": deps_installed,
                "commands_executed": commands_executed,
                "tests_performed": tests_performed,
                "remaining_issues": remaining_issues,
                "run_instructions": run_instructions,
            }
            final_status = "COMPLETED"
            db.execute(
                "UPDATE development_tasks SET status=?, steps_json=?, report_json=?, updated_at=? WHERE id=?",
                (final_status, json.dumps(steps), json.dumps(report), utcnow(), task_id),
            )
            db.audit("dev_task_completed", task_id=task_id, project_id=project_id, files_created=len(files_created))
        except asyncio.CancelledError:
            db.execute(
                "UPDATE development_tasks SET status='CANCELLED', error='Cancelled by user', updated_at=? WHERE id=?",
                (utcnow(), task_id),
            )
        except Exception as exc:
            log.exception("Developer task #%s failed", task_id)
            db.execute(
                "UPDATE development_tasks SET status='FAILED', error=?, updated_at=? WHERE id=?",
                (str(exc)[:1000], utcnow(), task_id),
            )
        finally:
            self._cancel_flags.pop(task_id, None)
            self._active_cmds.pop(task_id, None)
            self._emit(task_id)


developer_agent = DeveloperAgent()
