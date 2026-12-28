"""AutomationValidator: strict tool allowlist, schema validation, risk levels & SHA-256 approval binding."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from apps.app_manager import resolve_productivity_app

FORBIDDEN_ACTIONS = frozenset({
    "run_shell", "shell", "exec_cmd", "powershell", "cmd", "purchase", "buy", "checkout",
    "send_email", "send_message", "publish_post", "submit_form", "change_password",
    "disable_antivirus", "disable_firewall", "bypass_auth",
})

TOOL_RISK: dict[str, tuple[str, str]] = {
    "search_files": ("LOW", "Read-only search inside approved workspace."),
    "find_duplicates": ("LOW", "Read-only SHA-256 duplicate scan inside approved workspace."),
    "folder_sizes": ("LOW", "Read-only folder size calculation."),
    "inventory_files": ("LOW", "Read-only file inventory report."),
    "summarize_document": ("LOW", "Read-only document text extraction & summary."),
    "preview_organize": ("LOW", "Non-destructive preview of folder organization."),
    "create_folder": ("LOW", "Create a folder inside an approved workspace."),
    "list_processes": ("LOW", "Inspect running Windows processes and RAM/CPU usage."),
    "launch_app": ("LOW", "Launch an allowlisted Windows application."),
    "launch_profile": ("LOW", "Launch an approved application profile."),
    "focus_window": ("LOW", "Bring an application window to the foreground."),
    "screenshot": ("LOW", "Capture desktop or application screenshot."),
    "create_report": ("LOW", "Generate summary/report and store in personal memory."),
    "organize_folder": ("MODERATE", "Moves files into category subfolders (with backup & undo manifest)."),
    "rename_file": ("MODERATE", "Renames a file inside an approved workspace."),
    "copy_file": ("MODERATE", "Copies a file inside an approved workspace."),
    "move_file": ("MODERATE", "Moves a file inside an approved workspace."),
    "save_preference": ("MODERATE", "Saves a user-approved preference to personal memory."),
    "delete_file": ("HIGH", "Permanently deletes a file from an approved workspace."),
    "close_app": ("HIGH", "Closes or force-closes a running Windows application."),
}


def compute_params_hash(action_type: str, params: dict[str, Any]) -> str:
    payload = json.dumps({"action_type": action_type, "params": params or {}}, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def risk_rank(level: str) -> int:
    return {"LOW": 1, "MODERATE": 2, "HIGH": 3}.get((level or "LOW").upper(), 3)


def max_risk(levels: list[str]) -> str:
    if not levels:
        return "LOW"
    best = max(levels, key=risk_rank)
    return best if best in ("LOW", "MODERATE", "HIGH") else "HIGH"


class AutomationValidator:
    def validate_step(self, step: dict[str, Any]) -> dict[str, Any]:
        action_type = str(step.get("action_type") or step.get("type") or "").strip().lower()
        params = step.get("params") if isinstance(step.get("params"), dict) else {}
        description = str(step.get("description") or f"Execute {action_type}").strip()[:300]

        if not action_type:
            return {
                "action_type": "",
                "params": {},
                "description": description,
                "risk_level": "HIGH",
                "consequence": "Missing action type.",
                "valid": False,
                "validation_error": "action_type is required.",
                "params_hash": compute_params_hash("", {}),
            }
        if action_type in FORBIDDEN_ACTIONS:
            return {
                "action_type": action_type,
                "params": params,
                "description": description,
                "risk_level": "HIGH",
                "consequence": "Forbidden unsafe operation.",
                "valid": False,
                "validation_error": f"Action '{action_type}' is forbidden by FLYNN's security policy.",
                "params_hash": compute_params_hash(action_type, params),
            }
        if action_type not in TOOL_RISK:
            return {
                "action_type": action_type,
                "params": params,
                "description": description,
                "risk_level": "HIGH",
                "consequence": "Unrecognized action.",
                "valid": False,
                "validation_error": f"Action '{action_type}' is not in the allowed automation tool registry.",
                "params_hash": compute_params_hash(action_type, params),
            }

        risk, consequence = TOOL_RISK[action_type]
        err: str | None = None

        if action_type in ("search_files", "find_duplicates", "folder_sizes", "inventory_files", "preview_organize", "organize_folder"):
            if not str(params.get("directory") or "").strip():
                err = f"{action_type} requires 'directory'."
            elif action_type == "organize_folder" and params.get("overwrite"):
                risk = "HIGH"
                consequence = "Moves and potentially overwrites existing files."
        elif action_type in ("create_folder", "delete_file", "summarize_document"):
            if not str(params.get("path") or "").strip():
                err = f"{action_type} requires 'path'."
        elif action_type == "rename_file":
            if not str(params.get("path") or "").strip() or not str(params.get("new_name") or "").strip():
                err = "rename_file requires 'path' and 'new_name'."
            elif params.get("overwrite"):
                risk = "HIGH"
        elif action_type in ("copy_file", "move_file"):
            if not str(params.get("src") or "").strip() or not str(params.get("dst") or "").strip():
                err = f"{action_type} requires 'src' and 'dst'."
            elif params.get("overwrite"):
                risk = "HIGH"
        elif action_type == "launch_app":
            app = str(params.get("app") or "").strip()
            if not app:
                err = "launch_app requires 'app'."
            else:
                try:
                    params = {**params, "app": resolve_productivity_app(app)}
                except ValueError as exc:
                    err = str(exc)
        elif action_type == "launch_profile":
            if not str(params.get("profile") or "").strip():
                err = "launch_profile requires 'profile'."
        elif action_type == "close_app":
            if params.get("pid") is None and not str(params.get("name") or "").strip():
                err = "close_app requires 'pid' or 'name'."
            if params.get("force"):
                consequence = "Force-terminates the selected application process (unsaved data may be lost)."

        return {
            "action_type": action_type,
            "params": params,
            "description": description,
            "expected_result": str(step.get("expected_result") or "").strip()[:300],
            "risk_level": risk,
            "consequence": consequence,
            "valid": err is None,
            "validation_error": err,
            "params_hash": compute_params_hash(action_type, params),
        }

    def verify_approval_binding(self, approval: dict[str, Any], action_type: str, params: dict[str, Any]) -> bool:
        expected = compute_params_hash(action_type, params)
        return bool(approval.get("status") == "APPROVED" and approval.get("params_hash") == expected)


automation_validator = AutomationValidator()
