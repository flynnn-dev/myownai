"""AutomationRecovery: bounded self-recovery for recoverable automation errors."""
from __future__ import annotations

import time
from typing import Any

from apps import app_manager

MAX_RETRIES = 2


class AutomationRecovery:
    def suggest_and_wait(
        self,
        action_type: str,
        params: dict[str, Any],
        error: Exception,
        attempt: int,
    ) -> tuple[bool, str, dict[str, Any]]:
        """Attempt safe, non-destructive recovery within MAX_RETRIES."""
        if attempt >= MAX_RETRIES:
            return False, f"Max retries ({MAX_RETRIES}) reached: {error}", params

        msg = str(error).lower()
        if isinstance(error, FileNotFoundError) and action_type == "launch_app":
            app = str(params.get("app") or "")
            if app and app_manager.is_app_running(app):
                return True, f"Detected '{app}' already running; retrying focus/check.", params

        if action_type == "organize_folder" and ("exists" in msg or "collision" in msg):
            safe_params = {**params, "overwrite": False}
            return True, "Collision detected; switched to collision-safe unique naming.", safe_params

        if isinstance(error, (OSError, TimeoutError)) and action_type in (
            "search_files", "find_duplicates", "folder_sizes", "focus_window", "screenshot"
        ):
            time.sleep(0.35)
            return True, f"Transient error ({type(error).__name__}); retrying after brief pause.", params

        return False, f"Non-recoverable error: {error}", params


automation_recovery = AutomationRecovery()
