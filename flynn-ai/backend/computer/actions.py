"""Structured action schema and validation.

Every action proposed by the AI passes through `validate_action` before it is
shown to the user, and again right before execution. Anything that is not an
explicitly supported action type with valid parameters is rejected.
"""
from __future__ import annotations

from typing import Any

from computer import applications, keyboard, mouse
from config import config

ACTION_TYPES: dict[str, str] = {
    "open_app": "Open an allowlisted application and focus it",
    "type_text": "Type text into the focused window",
    "press_key": "Press a single key",
    "hotkey": "Press a keyboard shortcut",
    "mouse_move": "Move the mouse cursor",
    "click": "Click a mouse button",
    "double_click": "Double-click",
    "scroll": "Scroll the mouse wheel",
    "wait": "Wait before the next step",
    "screenshot": "Capture the screen",
}


class ActionValidationError(ValueError):
    pass


def _opt_point(params: dict) -> dict:
    has_x, has_y = params.get("x") is not None, params.get("y") is not None
    if has_x != has_y:
        raise ActionValidationError("Provide both x and y, or neither.")
    if has_x:
        x, y = mouse.validate_point(params["x"], params["y"])
        return {"x": x, "y": y}
    return {}


def _int(value, name: str, lo: int, hi: int) -> int:
    if isinstance(value, bool):
        raise ActionValidationError(f"{name} must be a number.")
    try:
        v = int(value)
    except (TypeError, ValueError) as exc:
        raise ActionValidationError(f"{name} must be an integer.") from exc
    if not lo <= v <= hi:
        raise ActionValidationError(f"{name} must be between {lo} and {hi}.")
    return v


def _validate_params(action_type: str, params: dict) -> tuple[dict, str, str | None]:
    """Return (normalized_params, risk, risk_reason)."""
    risk, reason = "normal", None

    if action_type == "open_app":
        key = applications.resolve_app_name(params.get("app") or params.get("name"))
        if applications.ALLOWED_APPS[key].resolve() is None:
            raise ActionValidationError(f"{applications.ALLOWED_APPS[key].label} is not installed.")
        return {"app": key}, risk, reason

    if action_type == "type_text":
        text = keyboard.validate_text(params.get("text"), config.max_type_chars)
        out: dict[str, Any] = {"text": text}
        if params.get("interval") is not None:
            try:
                out["interval"] = max(0.0, min(float(params["interval"]), 0.2))
            except (TypeError, ValueError) as exc:
                raise ActionValidationError("interval must be a number.") from exc
        return out, risk, reason

    if action_type == "press_key":
        key = keyboard.normalize_key(params.get("key"))
        presses = _int(params.get("presses", 1), "presses", 1, 20)
        risk, reason = keyboard.key_policy(key)
        return {"key": key, "presses": presses}, risk, reason

    if action_type == "hotkey":
        keys = params.get("keys")
        if isinstance(keys, str):
            keys = [k for k in keys.replace(" ", "").split("+") if k]
        if not isinstance(keys, list) or not 2 <= len(keys) <= 4:
            raise ActionValidationError("hotkey needs a list of 2-4 keys, e.g. [\"ctrl\", \"s\"].")
        norm = [keyboard.normalize_key(k) for k in keys]
        if len(set(norm)) != len(norm):
            raise ActionValidationError("hotkey contains duplicate keys.")
        risk, reason = keyboard.hotkey_policy(norm)
        if risk == "blocked":
            raise ActionValidationError(f"Shortcut {'+'.join(norm)} is blocked for safety: {reason}")
        return {"keys": norm}, risk, reason

    if action_type == "mouse_move":
        if params.get("x") is None or params.get("y") is None:
            raise ActionValidationError("mouse_move requires x and y.")
        return _opt_point(params), risk, reason

    if action_type == "click":
        button = str(params.get("button", "left")).lower()
        if button not in mouse.BUTTONS:
            raise ActionValidationError(f"button must be one of {', '.join(mouse.BUTTONS)}.")
        return {**_opt_point(params), "button": button}, risk, reason

    if action_type == "double_click":
        return _opt_point(params), risk, reason

    if action_type == "scroll":
        amount = _int(params.get("amount"), "amount", -50, 50)
        if amount == 0:
            raise ActionValidationError("amount must not be 0.")
        return {"amount": amount, **_opt_point(params)}, risk, reason

    if action_type == "wait":
        try:
            seconds = float(params.get("seconds", 1))
        except (TypeError, ValueError) as exc:
            raise ActionValidationError("seconds must be a number.") from exc
        if not 0.1 <= seconds <= 10:
            raise ActionValidationError("seconds must be between 0.1 and 10.")
        return {"seconds": round(seconds, 2)}, risk, reason

    if action_type == "screenshot":
        return {}, risk, reason

    raise ActionValidationError(f"Unsupported action type '{action_type}'.")


def default_description(action_type: str, p: dict) -> str:
    if action_type == "open_app":
        return f"Open {applications.ALLOWED_APPS[p['app']].label}"
    if action_type == "type_text":
        preview = p["text"] if len(p["text"]) <= 60 else p["text"][:57] + "..."
        return f"Type \"{preview}\""
    if action_type == "press_key":
        return f"Press {p['key']}" + (f" {p['presses']} times" if p.get("presses", 1) > 1 else "")
    if action_type == "hotkey":
        return f"Press {'+'.join(p['keys'])}"
    if action_type == "mouse_move":
        return f"Move mouse to ({p['x']}, {p['y']})"
    if action_type in ("click", "double_click"):
        where = f" at ({p['x']}, {p['y']})" if "x" in p else " at current position"
        verb = "Double-click" if action_type == "double_click" else f"{p.get('button', 'left').title()}-click"
        return verb + where
    if action_type == "scroll":
        return f"Scroll {'up' if p['amount'] > 0 else 'down'} {abs(p['amount'])}"
    if action_type == "wait":
        return f"Wait {p['seconds']}s"
    if action_type == "screenshot":
        return "Capture a screenshot"
    return action_type


def validate_action(raw: Any) -> dict:
    """Validate one raw action dict. Never raises - returns a result with `valid`."""
    if not isinstance(raw, dict):
        return {"type": "unknown", "params": {}, "description": str(raw)[:200], "valid": False,
                "validation_error": "Action must be a JSON object.", "risk": "normal", "risk_reason": None}
    action_type = str(raw.get("type") or raw.get("action") or "").strip().lower()
    params = raw.get("params") if isinstance(raw.get("params"), dict) else {
        k: v for k, v in raw.items() if k not in ("type", "action", "description")
    }
    description = str(raw.get("description") or "").strip()[:300]
    result = {"type": action_type or "unknown", "params": params, "description": description, "valid": False,
              "validation_error": None, "risk": "normal", "risk_reason": None}
    if action_type not in ACTION_TYPES:
        result["validation_error"] = (f"Unsupported action type '{action_type}'. Allowed: "
                                      + ", ".join(ACTION_TYPES))
        return result
    try:
        norm, risk, reason = _validate_params(action_type, params)
    except (ActionValidationError, ValueError) as exc:  # InvalidKey / InvalidCoordinates are ValueErrors
        result["validation_error"] = str(exc)
        return result
    result.update(params=norm, valid=True, risk=risk, risk_reason=reason,
                  description=description or default_description(action_type, norm))
    return result


def validate_plan(raw_actions: Any) -> list[dict]:
    if raw_actions is None:
        return []
    if not isinstance(raw_actions, list):
        raw_actions = [raw_actions]
    validated = [validate_action(a) for a in raw_actions[: config.max_actions_per_plan]]
    if len(raw_actions) > config.max_actions_per_plan:
        validated.append({"type": "unknown", "params": {}, "description": "Plan truncated", "valid": False,
                          "validation_error": f"Plans are limited to {config.max_actions_per_plan} actions.",
                          "risk": "normal", "risk_reason": None})
    return validated
