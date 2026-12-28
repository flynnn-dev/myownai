"""RecoveryPlanner: safe, bounded recovery suggestions for each failure class."""
from __future__ import annotations

from typing import Any


class RecoveryPlanner:
    def plan(self, failure_class: str, *, error: str | None = None, idempotent: bool = True) -> dict[str, Any]:
        if failure_class == "none":
            return {"action": "none", "retry_safe": False, "steps": []}
        if failure_class in ("transient_network", "rate_limit", "timeout"):
            return {
                "action": "retry_with_backoff" if idempotent else "ask_user_before_retry",
                "retry_safe": idempotent,
                "steps": [
                    "Wait briefly with exponential backoff.",
                    "Re-verify endpoint/resource state before retrying." if not idempotent else "Retry the idempotent call safely (max 2 retries).",
                ],
            }
        if failure_class == "approval_required":
            return {
                "action": "request_approval",
                "retry_safe": False,
                "steps": ["Show exact proposed parameters and consequence to user.", "Wait for explicit user approval bound to params hash."],
            }
        if failure_class == "ambiguous_context":
            return {
                "action": "ask_clarification",
                "retry_safe": False,
                "steps": ["Ask user to clarify the target project/file/window before acting."],
            }
        if failure_class == "permission_denied":
            return {
                "action": "halt_and_report",
                "retry_safe": False,
                "steps": ["Do not bypass permission boundary.", "Inform the user which workspace/permission is needed."],
            }
        if failure_class == "not_found":
            return {
                "action": "verify_target",
                "retry_safe": False,
                "steps": ["Refresh desktop/project listing to verify target name or path.", "Ask user if target moved or does not exist."],
            }
        return {
            "action": "report_error",
            "retry_safe": False,
            "steps": [f"Report exact error honestly: {(error or 'unknown')[:200]}", "Do not repeat failed operation blindly."],
        }


recovery_planner = RecoveryPlanner()
