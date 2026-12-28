"""Autonomous step validation, parameter hashing, and 3-tier risk classification."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from agent.task_state import RISK_HIGH, RISK_LOW, RISK_MODERATE
from computer import actions as stage1_actions
from computer import applications, browser, keyboard, mouse, verifier
from config import config
from vision import image_processor

AGENT_ACTION_TYPES: dict[str, str] = {
    **stage1_actions.ACTION_TYPES,
    "window_activate": "Activate and focus an open window",
    "window_resize": "Resize and position a window",
    "window_identify": "Inspect an application window",
    "clipboard_get": "Read text from the clipboard",
    "clipboard_set": "Write text to the clipboard",
    "verify_app": "Verify an application is open",
    "verify_file": "Verify a file exists in a safe folder",
    "verify_ui": "Verify a desktop UI element is visible",
    "observe": "Capture and analyze the current desktop",
    "browser_open": "Open a website in the managed browser",
    "browser_read": "Read page text and interactive DOM elements",
    "browser_click": "Click an element inside the browser DOM",
    "browser_fill": "Fill a non-sensitive browser form input",
    "browser_submit": "Submit a browser form (High Risk)",
    "browser_screenshot": "Capture a screenshot of the browser page",
    "browser_new_tab": "Open a new browser tab",
    "browser_switch_tab": "Switch to another browser tab",
    "browser_close_tab": "Close a browser tab",
    "browser_back": "Navigate back in browser history",
    "browser_forward": "Navigate forward in browser history",
    "browser_refresh": "Refresh the current browser page",
    "browser_select": "Select an option in a dropdown",
    "browser_scroll": "Scroll the browser page",
    "browser_download": "Download a permitted file into downloads folder",
}

_LOW_RISK_TYPES = {
    "open_app",
    "wait",
    "screenshot",
    "observe",
    "verify_app",
    "verify_file",
    "verify_ui",
    "window_identify",
    "window_activate",
    "browser_open",
    "browser_read",
    "browser_screenshot",
}

_MODERATE_RISK_TYPES = {
    "type_text",
    "press_key",
    "hotkey",
    "mouse_move",
    "click",
    "double_click",
    "scroll",
    "window_resize",
    "clipboard_get",
    "clipboard_set",
    "browser_click",
    "browser_fill",
}


def compute_params_hash(action_type: str, params: dict) -> str:
    canonical = json.dumps({"type": action_type, "params": params}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _consequence_for(action_type: str, params: dict, risk_level: int, risk_reason: str | None) -> str:
    if risk_reason:
        return risk_reason
    if action_type == "open_app":
        return f"Launches or focuses {applications.ALLOWED_APPS[params['app']].label}."
    if action_type == "type_text":
        return f"Types {len(params['text'])} character(s) into the active window."
    if action_type == "hotkey":
        return f"Sends keyboard shortcut {'+'.join(params['keys'])} to the active window."
    if action_type == "browser_open":
        return f"Navigates managed Chromium browser to {params['url']}."
    if action_type == "browser_fill":
        return f"Enters text into browser field '{params['selector']}'."
    if action_type == "browser_submit":
        return "Submits the current web form, which may transmit data or trigger server actions."
    if action_type == "verify_file":
        return f"Checks whether '{params['path']}' exists on disk."
    if risk_level == RISK_LOW:
        return "Read-only observation, verification, or safe app/page viewing."
    if risk_level == RISK_HIGH:
        return "High-impact operation; review exact parameters before approving."
    return "Interacts with the active desktop window or browser."


def _default_validation(action_type: str, params: dict) -> tuple[str, str]:
    if action_type == "open_app":
        label = applications.ALLOWED_APPS[params["app"]].label
        return f"{label} window opens and receives focus", f"app_open:{params['app']}"
    if action_type == "verify_app":
        return f"{params['app']} is running", f"app_open:{params['app']}"
    if action_type == "verify_file":
        return f"File exists at {params['path']}", f"file_exists:{params['path']}"
    if action_type == "verify_ui":
        return f"UI element '{params['name']}' is visible", f"ui_visible:{params['name']}"
    if action_type == "browser_open":
        return f"Browser loads {params['url']}", "browser_loaded"
    if action_type == "browser_submit":
        return "Form submission completes cleanly", "browser_loaded"
    if action_type == "type_text":
        return "Text entered into the active control", "focus_intact"
    if action_type == "hotkey":
        return f"Shortcut {'+'.join(params['keys'])} triggers expected UI change", "step_executed"
    return "Action completes without error", "step_executed"


def _maybe_map_image_coords(params: dict) -> dict:
    if params.get("image_coordinates") and params.get("x") is not None and params.get("y") is not None:
        iw = int(params.get("image_width") or 0)
        ih = int(params.get("image_height") or 0)
        sw, sh = mouse.validate_point(0, 0)  # probe not needed, use windows.screen_size
        from computer import windows
        sw, sh = windows.screen_size()
        if iw > 0 and ih > 0:
            sx, sy = image_processor.map_to_screen(
                params["x"], params["y"], width=sw, height=sh, image_width=iw, image_height=ih
            )
            cleaned = {k: v for k, v in params.items() if k not in ("image_coordinates", "image_width", "image_height")}
            cleaned["x"], cleaned["y"] = sx, sy
            return cleaned
    return params


def validate_agent_step(
    raw: Any,
    *,
    allowed_domains: list[str] | tuple[str, ...] | None = None,
    default_max_retries: int = 2,
) -> dict:
    """Validate one Stage 2 autonomous step, assign Risk Level 1-3, and compute params_hash."""
    if not isinstance(raw, dict):
        return {
            "action_type": "unknown",
            "params": {},
            "params_hash": compute_params_hash("unknown", {}),
            "description": str(raw)[:200],
            "expected_result": "",
            "validation_condition": "",
            "risk_level": RISK_HIGH,
            "risk_reason": "Invalid step payload",
            "consequence": "Step cannot be executed.",
            "valid": False,
            "validation_error": "Step must be a JSON object.",
            "max_retries": 0,
        }

    action_type = str(raw.get("action_type") or raw.get("type") or raw.get("action") or "").strip().lower()
    raw_params = raw.get("params") if isinstance(raw.get("params"), dict) else {}
    description = str(raw.get("description") or "").strip()[:300]
    expected_result = str(raw.get("expected_result") or "").strip()[:300]
    validation_condition = str(raw.get("validation_condition") or "").strip()[:300]
    try:
        max_retries = max(0, min(int(raw.get("max_retries", default_max_retries)), 2))
    except (TypeError, ValueError):
        max_retries = min(2, default_max_retries)

    if action_type not in AGENT_ACTION_TYPES:
        return {
            "action_type": action_type or "unknown",
            "params": raw_params,
            "params_hash": compute_params_hash(action_type or "unknown", raw_params),
            "description": description or f"Unsupported step '{action_type}'",
            "expected_result": expected_result,
            "validation_condition": validation_condition,
            "risk_level": RISK_HIGH,
            "risk_reason": "Action type is not in FLYNN's safe allowlist.",
            "consequence": "Blocked by security policy.",
            "valid": False,
            "validation_error": f"Unsupported action_type '{action_type}'.",
            "max_retries": 0,
        }

    # Normalize & validate Stage 1 actions first when applicable
    if action_type in stage1_actions.ACTION_TYPES:
        mapped_params = _maybe_map_image_coords(raw_params)
        s1 = stage1_actions.validate_action(
            {"type": action_type, "params": mapped_params, "description": description}
        )
        if not s1["valid"]:
            return {
                "action_type": action_type,
                "params": raw_params,
                "params_hash": compute_params_hash(action_type, raw_params),
                "description": s1["description"] or description or action_type,
                "expected_result": expected_result,
                "validation_condition": validation_condition,
                "risk_level": RISK_HIGH,
                "risk_reason": s1["validation_error"],
                "consequence": "Blocked by input validation.",
                "valid": False,
                "validation_error": s1["validation_error"],
                "max_retries": 0,
            }
        norm = s1["params"]
        if action_type in ("click", "double_click") and isinstance(raw_params.get("ui_target"), str):
            norm["ui_target"] = raw_params["ui_target"].strip()[:120]
        if s1.get("risk") == "destructive":
            risk_level = RISK_HIGH
            risk_reason = s1.get("risk_reason")
        elif action_type in _LOW_RISK_TYPES:
            risk_level = RISK_LOW
            risk_reason = None
        else:
            risk_level = RISK_MODERATE
            risk_reason = None
        desc = description or s1["description"]
        exp_def, val_def = _default_validation(action_type, norm)
        return {
            "action_type": action_type,
            "params": norm,
            "params_hash": compute_params_hash(action_type, norm),
            "description": desc,
            "expected_result": expected_result or exp_def,
            "validation_condition": validation_condition or val_def,
            "risk_level": risk_level,
            "risk_reason": risk_reason,
            "consequence": _consequence_for(action_type, norm, risk_level, risk_reason),
            "valid": True,
            "validation_error": None,
            "max_retries": max_retries,
        }

    # Validate Stage 2 actions
    try:
        norm, risk_level, risk_reason, default_desc = _validate_stage2_params(
            action_type, raw_params, allowed_domains=allowed_domains
        )
    except (ValueError, PermissionError) as exc:
        return {
            "action_type": action_type,
            "params": raw_params,
            "params_hash": compute_params_hash(action_type, raw_params),
            "description": description or action_type,
            "expected_result": expected_result,
            "validation_condition": validation_condition,
            "risk_level": RISK_HIGH,
            "risk_reason": str(exc),
            "consequence": "Blocked by validation policy.",
            "valid": False,
            "validation_error": str(exc),
            "max_retries": 0,
        }

    exp_def, val_def = _default_validation(action_type, norm)
    return {
        "action_type": action_type,
        "params": norm,
        "params_hash": compute_params_hash(action_type, norm),
        "description": description or default_desc,
        "expected_result": expected_result or exp_def,
        "validation_condition": validation_condition or val_def,
        "risk_level": risk_level,
        "risk_reason": risk_reason,
        "consequence": _consequence_for(action_type, norm, risk_level, risk_reason),
        "valid": True,
        "validation_error": None,
        "max_retries": max_retries,
    }


def _validate_stage2_params(
    action_type: str,
    params: dict,
    *,
    allowed_domains: list[str] | tuple[str, ...] | None = None,
) -> tuple[dict, int, str | None, str]:
    if action_type == "window_activate":
        target = str(params.get("target") or params.get("app") or params.get("title") or "").strip()[:120]
        if not target:
            raise ValueError("window_activate requires 'target' window title or app name.")
        return {"target": target}, RISK_LOW, None, f"Activate window '{target}'"

    if action_type == "window_resize":
        target = str(params.get("target") or params.get("app") or "").strip()[:120]
        w = int(params.get("width", 1000))
        h = int(params.get("height", 700))
        if w < 240 or h < 180 or w > 7680 or h > 4320:
            raise ValueError("Window dimensions must be reasonable screen sizes.")
        out: dict[str, Any] = {"target": target, "width": w, "height": h}
        if params.get("x") is not None:
            out["x"] = max(0, int(params["x"]))
        if params.get("y") is not None:
            out["y"] = max(0, int(params["y"]))
        return out, RISK_MODERATE, None, f"Resize window '{target or 'active'}' to {w}x{h}"

    if action_type == "window_identify":
        target = str(params.get("target") or "").strip()[:120]
        return ({"target": target} if target else {}), RISK_LOW, None, "Identify active window"

    if action_type == "clipboard_get":
        return {}, RISK_LOW if not params.get("sensitive") else RISK_MODERATE, None, "Read clipboard text"

    if action_type == "clipboard_set":
        text = keyboard.validate_text(params.get("text"), config.max_type_chars)
        return {"text": text}, RISK_MODERATE, None, f"Copy {len(text)} character(s) to clipboard"

    if action_type == "verify_app":
        app = str(params.get("app") or params.get("target") or "").strip()[:120]
        if not app:
            raise ValueError("verify_app requires 'app'.")
        return {"app": app}, RISK_LOW, None, f"Confirm {app} is open"

    if action_type == "verify_file":
        raw_path = str(params.get("path") or "").strip()
        resolved = verifier.resolve_safe_path(raw_path)
        out = {"path": str(resolved)}
        if params.get("min_bytes") is not None:
            out["min_bytes"] = max(0, int(params["min_bytes"]))
        if isinstance(params.get("contains"), str) and params["contains"].strip():
            out["contains"] = params["contains"][:200]
        return out, RISK_LOW, None, f"Verify file exists: {resolved.name}"

    if action_type == "verify_ui":
        name = str(params.get("name") or params.get("target") or "").strip()[:120]
        if not name:
            raise ValueError("verify_ui requires element 'name'.")
        out = {"name": name}
        if isinstance(params.get("category"), str) and params["category"].strip():
            out["category"] = params["category"].strip()[:40]
        return out, RISK_LOW, None, f"Verify UI element '{name}' is visible"

    if action_type == "observe":
        prompt = str(params.get("prompt") or "").strip()[:240]
        return ({"prompt": prompt} if prompt else {}), RISK_LOW, None, "Inspect current desktop screen"

    if action_type == "browser_open":
        url = browser.validate_url(params.get("url") or "", allowed_domains=allowed_domains)
        return {"url": url}, RISK_LOW, None, f"Open {url} in browser"

    if action_type == "browser_read":
        return {}, RISK_LOW, None, "Read active browser page content"

    if action_type == "browser_click":
        selector = str(params.get("selector") or params.get("target") or "").strip()[:200]
        if not selector:
            raise ValueError("browser_click requires 'selector'.")
        risk = RISK_HIGH if browser._PURCHASE_RE.search(selector) else RISK_MODERATE
        reason = "Clicking a purchase/checkout button is High Risk." if risk == RISK_HIGH else None
        return {"selector": selector}, risk, reason, f"Click '{selector}' in browser"

    if action_type == "browser_fill":
        selector = str(params.get("selector") or params.get("field") or "").strip()[:200]
        value = str(params.get("value") or params.get("text") or "")
        if not selector:
            raise ValueError("browser_fill requires 'selector'.")
        if browser._SENSITIVE_FIELD_RE.search(selector):
            raise PermissionError("Password, PIN, and payment inputs require direct user involvement.")
        if len(value) > config.max_type_chars:
            raise ValueError(f"Browser input text exceeds {config.max_type_chars} characters.")
        return {"selector": selector, "value": value}, RISK_MODERATE, None, f"Fill '{selector}' in browser"

    if action_type == "browser_submit":
        selector = str(params.get("selector") or "").strip()[:200]
        out = {"selector": selector} if selector else {}
        return (
            out,
            RISK_HIGH,
            "Submitting a web form sends data externally and requires explicit Level 3 approval.",
            f"Submit form{f' ({selector})' if selector else ''}",
        )

    if action_type == "browser_screenshot":
        return {}, RISK_LOW, None, "Capture browser screenshot"

    if action_type == "browser_new_tab":
        raw_url = str(params.get("url") or "").strip()
        if raw_url:
            clean = browser.validate_url(raw_url, allowed_domains)
            return {"url": clean}, RISK_LOW, None, f"Open new tab at {clean}"
        return {}, RISK_LOW, None, "Open new blank browser tab"

    if action_type == "browser_switch_tab":
        idx = max(0, int(params.get("index", 0)))
        return {"index": idx}, RISK_LOW, None, f"Switch to browser tab #{idx}"

    if action_type == "browser_close_tab":
        idx = params.get("index")
        out = {"index": max(0, int(idx))} if idx is not None else {}
        return out, RISK_MODERATE, None, "Close browser tab"

    if action_type in ("browser_back", "browser_forward", "browser_refresh"):
        return {}, RISK_LOW, None, f"Browser {action_type.replace('browser_', '')}"

    if action_type == "browser_select":
        selector = str(params.get("selector") or "").strip()[:200]
        value = str(params.get("value") or params.get("option") or "").strip()[:200]
        if not selector or not value:
            raise ValueError("browser_select requires 'selector' and 'value'.")
        return {"selector": selector, "value": value}, RISK_MODERATE, None, f"Select '{value}' in '{selector}'"

    if action_type == "browser_scroll":
        direction = str(params.get("direction") or "down").lower()
        if direction not in ("up", "down"):
            direction = "down"
        amount = max(100, min(5000, int(params.get("amount", 600))))
        return {"direction": direction, "amount": amount}, RISK_LOW, None, f"Scroll browser {direction} {amount}px"

    if action_type == "browser_download":
        from browser.browser_security import is_executable_filename, validate_url as b_validate_url
        url = b_validate_url(params.get("url") or "", allowed_domains=allowed_domains)
        is_exec = is_executable_filename(url)
        risk = RISK_HIGH if is_exec else RISK_MODERATE
        reason = "Downloading an executable file requires Level 3 confirmation." if is_exec else None
        return {"url": url, "confirm_executable": bool(params.get("confirm_executable", False))}, risk, reason, f"Download {url}"

    raise ValueError(f"Unsupported action_type '{action_type}'.")


def validate_agent_plan(
    raw_steps: Any,
    *,
    allowed_domains: list[str] | tuple[str, ...] | None = None,
    max_steps: int | None = None,
    max_retries: int = 2,
) -> list[dict]:
    limit = max_steps or config.agent_max_steps
    if raw_steps is None:
        return []
    if not isinstance(raw_steps, list):
        raw_steps = [raw_steps]
    validated = [
        validate_agent_step(s, allowed_domains=allowed_domains, default_max_retries=max_retries)
        for s in raw_steps[:limit]
    ]
    if len(raw_steps) > limit:
        validated.append(
            validate_agent_step({"action_type": "unknown", "description": f"Truncated at {limit} step limit"})
        )
    return validated
