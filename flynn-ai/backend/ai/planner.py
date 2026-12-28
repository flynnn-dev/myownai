"""AI action planner.

The model must answer with JSON: {"reply": str, "actions": [...]}. Actions are
validated against the strict schema in computer.actions. The planner NEVER
executes anything - it only produces proposals that wait for human approval.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime

from ai.provider import ChatMessage, ProviderManager
from computer.actions import validate_plan
from computer.applications import ALLOWED_APPS
from computer.screenshot import get_resolution

log = logging.getLogger("flynn.planner")

SYSTEM_PROMPT = """You are FLYNN, a personal AI desktop assistant running on the user's Windows computer.
You chat naturally and you can PROPOSE computer actions. Proposed actions only run after the user
clicks Approve, so never claim an action has already happened.

ALWAYS respond with a single JSON object and nothing else:
{{"reply": "<what you say to the user; concise and friendly, it may be read aloud>",
  "actions": [{{"type": "<action type>", "params": {{...}}, "description": "<short human-readable step>"}}]}}

Use "actions": [] for normal conversation, questions and anything that needs no computer control.
When you propose actions, say in "reply" what you plan to do and that it is waiting for approval.

ALLOWED ACTION TYPES (use only these, exactly as written):
- open_app      params {{"app": one of [{apps}]}}  - launches the app AND focuses its window.
- type_text     params {{"text": "..."}}  - types into the focused window. Use \\n for new lines.
- press_key     params {{"key": "enter", "presses": 1}}  - keys: enter, tab, esc, backspace, delete, space,
                up, down, left, right, home, end, pageup, pagedown, f1-f12, a-z, 0-9.
- hotkey        params {{"keys": ["ctrl", "s"]}}  - a 2-4 key shortcut.
- mouse_move    params {{"x": int, "y": int}}
- click         params {{"x": int, "y": int, "button": "left"|"right"|"middle"}}  (omit x,y = current position)
- double_click  params {{"x": int, "y": int}}
- scroll        params {{"amount": int}}  (positive = up, negative = down; optional x, y)
- wait          params {{"seconds": 0.1-10}}
- screenshot    params {{}}  - captures the screen for the user.

SCREEN: {width}x{height} pixels, (0,0) is the top-left corner. Coordinates must be inside the screen.

RULES:
- After open_app you can type immediately; do not add clicks or waits to focus the new window.
- Never use the Run dialog (win+r), terminals, PowerShell, cmd, or anything that executes commands.
  Only the allowlisted apps can be opened. If asked for something unsupported, explain politely.
- Never delete files or perform destructive steps unless the user explicitly asked for it.
- Only use mouse coordinates when the user gave them or you can see a screenshot.
- Keep plans minimal and in the correct order. Do not repeat a plan that was already executed.
- Messages starting with "[Execution result]" report what happened to an earlier plan.
{screenshot_note}
Current local time: {now}.
{preferences}"""

EXAMPLE_USER = "Flynn, open Notepad and write Hello, this is my personal AI."
EXAMPLE_ASSISTANT = json.dumps({
    "reply": "Sure! I'll open Notepad and type your message. Approve the plan to go ahead.",
    "actions": [
        {"type": "open_app", "params": {"app": "notepad"}, "description": "Open Notepad"},
        {"type": "type_text", "params": {"text": "Hello, this is my personal AI."},
         "description": "Type the message"},
    ],
})


@dataclass
class PlanResult:
    reply: str
    actions: list[dict]
    provider: str
    model: str
    latency_ms: int
    fallback_used: bool = False
    provider_errors: list[str] = field(default_factory=list)
    raw_parse_ok: bool = True


def build_system_prompt(preferences: dict, screenshot_info: dict | None) -> str:
    res = get_resolution()
    prefs = []
    if preferences.get("user_name"):
        prefs.append(f"The user's name is {preferences['user_name']}.")
    if preferences.get("custom_instructions"):
        prefs.append(f"User instructions: {preferences['custom_instructions']}")
    shot_note = ""
    if screenshot_info:
        shot_note = (f"- A screenshot of the screen is attached to the latest user message. It is "
                     f"{screenshot_info['image_width']}x{screenshot_info['image_height']}; multiply image "
                     f"coordinates by {screenshot_info['width'] / screenshot_info['image_width']:.3f} to get "
                     f"screen coordinates for mouse actions.\n")
    return SYSTEM_PROMPT.format(
        apps=", ".join(ALLOWED_APPS),
        width=res["width"],
        height=res["height"],
        screenshot_note=shot_note,
        now=datetime.now().strftime("%A %d %B %Y, %H:%M"),
        preferences=("USER PREFERENCES:\n" + "\n".join(prefs)) if prefs else "",
    )


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def parse_model_output(text: str) -> tuple[dict | None, bool]:
    """Extract the JSON object from a model reply. Returns (data, ok)."""
    cleaned = _FENCE.sub("", text.strip())
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            return data, True
    except json.JSONDecodeError:
        pass
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            data = json.loads(cleaned[start:end + 1])
            if isinstance(data, dict):
                return data, True
        except json.JSONDecodeError:
            pass
    return None, False


async def plan(manager: ProviderManager, *, history: list[dict], user_message: str, preferences: dict,
               screenshot: dict | None = None) -> PlanResult:
    messages: list[ChatMessage] = [
        {"role": "system", "content": build_system_prompt(preferences, screenshot)},
        {"role": "user", "content": EXAMPLE_USER},
        {"role": "assistant", "content": EXAMPLE_ASSISTANT},
    ]
    for m in history:
        messages.append({"role": m["role"], "content": m["content"]})
    current: ChatMessage = {"role": "user", "content": user_message}
    if screenshot:
        current["images"] = [screenshot["image"]]
    messages.append(current)

    result = await manager.complete(messages, json_mode=True)
    data, ok = parse_model_output(result.text)
    if not ok or data is None:
        log.info("Model returned non-JSON output; treating it as plain reply.")
        return PlanResult(result.text.strip(), [], result.provider, result.model, result.latency_ms,
                          result.fallback_used, result.errors, raw_parse_ok=False)

    reply = data.get("reply") or data.get("message") or data.get("response") or ""
    if not isinstance(reply, str):
        reply = json.dumps(reply)
    actions = validate_plan(data.get("actions") or [])
    if not reply.strip():
        reply = "Here is my plan. Please review and approve it." if actions else "Done."
    return PlanResult(reply.strip(), actions, result.provider, result.model, result.latency_ms,
                      result.fallback_used, result.errors)
