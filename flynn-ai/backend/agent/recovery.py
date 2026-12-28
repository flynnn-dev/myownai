"""Self-correction & error recovery strategies for FLYNN Stage 2."""
from __future__ import annotations

import time

from computer import applications, verifier, windows
from computer.browser import browser_controller
from vision import screen_context, ui_detector


def attempt_recovery(step: dict, error_msg: str, ctx: dict) -> dict:
    """Inspect why a step failed and try a safe deterministic recovery before retrying.

    Returns:
        {
          "recovered": bool,        # True if runtime context was repaired for retry
          "should_retry": bool,     # False when retrying cannot help (ask user instead)
          "note": str,              # Human-readable recovery explanation
          "updated_params": dict | None,  # Non-consequential runtime adjustment (e.g. UIA coordinates)
        }
    """
    atype = step["action_type"]
    params = dict(step["params"])

    if atype == "open_app":
        app = params.get("app", "")
        check = verifier.verify_app_open(app)
        if check.get("verified"):
            try:
                win = windows.activate_window(app)
                ctx["target_hwnd"] = win.hwnd
                ctx["target_pid"] = win.pid
                return {
                    "recovered": True,
                    "should_retry": True,
                    "note": f"Found {app} already running (\"{win.title}\") and brought it to focus.",
                    "updated_params": None,
                }
            except Exception as exc:
                return {
                    "recovered": False,
                    "should_retry": True,
                    "note": f"{app} appears running but refused focus ({exc}); retrying launch.",
                    "updated_params": None,
                }
        spec = applications.ALLOWED_APPS.get(app)
        if spec and spec.resolve() is None:
            return {
                "recovered": False,
                "should_retry": False,
                "note": f"{spec.label} is not installed on this system; cannot retry.",
                "updated_params": None,
            }
        time.sleep(0.5)
        return {
            "recovered": False,
            "should_retry": True,
            "note": f"{app} launch failed ({error_msg}); waiting briefly before retry.",
            "updated_params": None,
        }

    if atype in ("browser_open", "browser_click", "browser_fill", "browser_read", "browser_submit"):
        status = browser_controller.status()
        if not status.get("open") and atype != "browser_open":
            return {
                "recovered": False,
                "should_retry": False,
                "note": "Managed browser is not open; open a URL first.",
                "updated_params": None,
            }
        if "allowlist" in error_msg.lower() or "blocked" in error_msg.lower() or "password" in error_msg.lower():
            return {
                "recovered": False,
                "should_retry": False,
                "note": f"Stopped by security policy: {error_msg}",
                "updated_params": None,
            }
        time.sleep(1.0)
        return {
            "recovered": False,
            "should_retry": True,
            "note": f"Browser step encountered '{error_msg}'; waited for page load and retrying.",
            "updated_params": None,
        }

    if atype in ("click", "double_click"):
        ui_query = params.get("ui_target")
        fresh_ctx = screen_context.capture_context(include_image=False)
        if ui_query:
            target_hwnd = fresh_ctx["active_window"]["hwnd"] if fresh_ctx.get("active_window") else None
            match = ui_detector.find_element(ui_query, hwnd=target_hwnd)
            if match:
                return {
                    "recovered": True,
                    "should_retry": True,
                    "note": f"UI Automation re-located '{ui_query}' at ({match['center']['x']}, {match['center']['y']}).",
                    "updated_params": {**params, "x": match["center"]["x"], "y": match["center"]["y"]},
                }
            return {
                "recovered": False,
                "should_retry": False,
                "note": f"Could not identify UI element '{ui_query}' via UI Automation; user guidance needed.",
                "updated_params": None,
            }
        time.sleep(0.4)
        return {
            "recovered": False,
            "should_retry": True,
            "note": f"Desktop click error ({error_msg}); refreshed desktop state and retrying.",
            "updated_params": None,
        }

    if atype in ("type_text", "press_key", "hotkey"):
        target_hwnd = ctx.get("target_hwnd")
        if target_hwnd and windows.focus_window(target_hwnd):
            time.sleep(0.3)
            return {
                "recovered": True,
                "should_retry": True,
                "note": "Re-focused target window before retrying keyboard action.",
                "updated_params": None,
            }
        prev = windows.previous_non_dashboard_window()
        if prev and windows.focus_window(prev.hwnd):
            ctx["target_hwnd"], ctx["target_pid"] = prev.hwnd, prev.pid
            return {
                "recovered": True,
                "should_retry": True,
                "note": f"Focused \"{prev.title}\" before retrying keyboard action.",
                "updated_params": None,
            }
        return {
            "recovered": False,
            "should_retry": True,
            "note": f"Target focus lost ({error_msg}); retrying after short delay.",
            "updated_params": None,
        }

    if atype == "verify_file":
        time.sleep(0.6)
        return {
            "recovered": False,
            "should_retry": True,
            "note": "File not visible yet; waiting 0.6s for disk flush and re-verifying.",
            "updated_params": None,
        }

    time.sleep(0.4)
    return {
        "recovered": False,
        "should_retry": True,
        "note": f"Step failed ({error_msg}); retrying within limit.",
        "updated_params": None,
    }
