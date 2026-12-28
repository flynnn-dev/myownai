"""High-level controlled development command manager with WS streaming & approvals."""
from __future__ import annotations

import threading
import uuid
from typing import Any

from agent.task_manager import ws_hub
from config import config
from database import db
from terminal import execution_history
from terminal.command_validator import validate_command
from terminal.process_manager import process_manager
from workspace.manager import workspace_manager


class CommandApprovalRequired(PermissionError):
    def __init__(self, message: str, *, risk_level: int, command_display: str, approval_hash: str):
        super().__init__(message)
        self.risk_level = risk_level
        self.command_display = command_display
        self.approval_hash = approval_hash


class CommandManager:
    def _stream_chunk(self, command_id: str, stream_name: str, chunk: str) -> None:
        ws_hub.broadcast_sync(
            "dev_command_output",
            {"command_id": command_id, "stream": stream_name, "chunk": chunk},
        )

    def _emit_updated(self, record: dict[str, Any]) -> None:
        ws_hub.broadcast_sync("dev_command_updated", {"command": record})

    def running_count(self) -> int:
        return process_manager.running_count()

    def execute(
        self,
        project_id: int,
        command: str | list[str],
        *,
        approved: bool = False,
        timeout_s: float | None = None,
        task_id: int | None = None,
        background: bool = False,
    ) -> dict[str, Any]:
        root = workspace_manager.project_root(project_id)
        validated = validate_command(project_id, root, command)
        cmd_id = f"cmd-{uuid.uuid4().hex[:12]}"

        if validated.risk_level >= 2 and not approved:
            msg = (
                f"Command '{validated.display}' is Risk Level {validated.risk_level} "
                f"({validated.reason}). Explicit approval is required."
            )
            execution_history.insert_command(
                project_id=project_id,
                task_id=task_id,
                command_id=cmd_id,
                argv=list(validated.logical_argv),
                display=validated.display,
                cwd=str(root),
                risk_level=validated.risk_level,
                approved=False,
                status="blocked",
                stderr=msg,
            )
            db.audit("dev_command_blocked", project_id=project_id, command=validated.display, risk=validated.risk_level)
            raise CommandApprovalRequired(
                msg,
                risk_level=validated.risk_level,
                command_display=validated.display,
                approval_hash=validated.approval_hash,
            )

        rec = execution_history.insert_command(
            project_id=project_id,
            task_id=task_id,
            command_id=cmd_id,
            argv=list(validated.logical_argv),
            display=validated.display,
            cwd=str(root),
            risk_level=validated.risk_level,
            approved=approved or validated.risk_level == 1,
            status="running",
        )
        self._emit_updated(rec)
        db.audit("dev_command_started", project_id=project_id, command_id=cmd_id, command=validated.display)

        eff_timeout = float(timeout_s if timeout_s is not None else config.dev_command_timeout)

        def _run_and_finalize() -> dict[str, Any]:
            res = process_manager.run_process(
                cmd_id,
                validated.resolved_argv,
                root,
                timeout_s=eff_timeout,
                on_chunk=self._stream_chunk,
            )
            done = execution_history.finish_command(
                cmd_id,
                status=res.status,
                exit_code=res.exit_code,
                stdout=res.stdout,
                stderr=res.stderr,
                duration_ms=res.duration_ms,
            )
            workspace_manager.touch_project(project_id)
            db.audit(
                "dev_command_finished",
                project_id=project_id,
                command_id=cmd_id,
                status=res.status,
                exit_code=res.exit_code,
                duration_ms=res.duration_ms,
            )
            self._emit_updated(done)
            return done

        if background:
            threading.Thread(target=_run_and_finalize, daemon=True).start()
            return rec
        return _run_and_finalize()

    def cancel(self, command_id: str) -> dict[str, Any]:
        cancelled = process_manager.cancel(command_id)
        rec = execution_history.get_command(command_id)
        if not rec:
            raise KeyError(f"Command '{command_id}' not found.")
        if cancelled:
            db.audit("dev_command_cancelled", command_id=command_id)
        return rec

    def cancel_all(self, reason: str = "emergency_stop") -> int:
        n = process_manager.cancel_all(reason)
        if n:
            db.audit("dev_commands_cancelled_all", count=n, reason=reason)
        return n

    def history(self, project_id: int | None = None, limit: int = 40) -> list[dict[str, Any]]:
        return execution_history.list_history(project_id=project_id, limit=limit)


command_manager = CommandManager()
