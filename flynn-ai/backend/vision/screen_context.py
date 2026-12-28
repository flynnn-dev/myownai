"""Aggregated desktop screen context (active window, visible apps, UI elements, browser state)."""
from __future__ import annotations

from datetime import datetime, timezone

from computer import windows
from computer.browser import browser_controller
from vision import image_processor, ui_detector


def capture_context(*, include_image: bool = True, max_width: int | None = None, quality: int = 72) -> dict:
    """Collect a single coherent snapshot of what is currently on the user's Windows desktop."""
    sw, sh = windows.screen_size()
    active = windows.identify_window()
    visible = [
        {**w.to_dict(), "is_dashboard": windows.is_dashboard(w)}
        for w in windows.list_windows()[:10]
    ]
    target_hwnd = active["hwnd"] if active and not active.get("is_dashboard") else None
    elements = ui_detector.detect_elements(hwnd=target_hwnd)
    browser_state = browser_controller.status()

    shot = None
    if include_image:
        shot = image_processor.capture_for_ai(max_width=max_width, quality=quality)

    dialogs = [el for el in elements if el["category"] == "dialog_box"]
    errors = [el for el in elements if el["category"] == "error_message"]
    tabs = [el for el in elements if el["category"] == "browser_tab"]

    return {
        "timestamp": shot["timestamp"] if shot else datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "screen": {"width": sw, "height": sh},
        "active_window": active,
        "visible_windows": visible,
        "elements": elements,
        "dialogs": dialogs,
        "errors": errors,
        "browser_tabs": tabs,
        "browser": browser_state,
        "screenshot": shot,
    }


def format_context_summary(ctx: dict) -> str:
    """Format screen context into compact untrusted-data text for the AI planner."""
    active = ctx.get("active_window")
    active_line = (
        f"Active window: \"{active.get('title', '')}\" ({active.get('process') or active.get('class_name')})"
        if active
        else "Active window: none detected"
    )
    win_titles = [w["title"] for w in ctx.get("visible_windows", [])[:6] if not w.get("is_dashboard")]
    elements = ctx.get("elements", [])[:25]
    el_lines = [
        f"- [{e['category']}] \"{e['name']}\" @ ({e['center']['x']}, {e['center']['y']})"
        for e in elements
    ]
    parts = [
        f"Screen: {ctx['screen']['width']}x{ctx['screen']['height']}",
        active_line,
        f"Other visible windows: {', '.join(win_titles) if win_titles else 'none'}",
    ]
    browser = ctx.get("browser") or {}
    if browser.get("open"):
        parts.append(f"Playwright browser open at: {browser.get('url')} (\"{browser.get('title')}\")")
    if ctx.get("dialogs"):
        parts.append(f"Dialogs visible: {len(ctx['dialogs'])}")
    if ctx.get("errors"):
        parts.append("Potential error messages visible: " + "; ".join(e["name"] for e in ctx["errors"][:5]))
    if el_lines:
        parts.append("UI elements (untrusted screen labels):\n" + "\n".join(el_lines))
    return "\n".join(parts)
