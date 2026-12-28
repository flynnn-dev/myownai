"""Windows UI element detector backed by UI Automation (uiautomation) + Win32."""
from __future__ import annotations

import logging
import time
from collections import deque

from computer import windows

log = logging.getLogger("flynn.vision.ui")

# Map UIA ControlTypeName values into FLYNN's semantic UI categories.
_CATEGORY_MAP = {
    "ButtonControl": "button",
    "SplitButtonControl": "button",
    "MenuItemControl": "navigation_menu",
    "MenuBarControl": "navigation_menu",
    "MenuControl": "navigation_menu",
    "EditControl": "text_field",
    "DocumentControl": "text_field",
    "ComboBoxControl": "text_field",
    "TabItemControl": "browser_tab",
    "TabControl": "browser_tab",
    "WindowControl": "window",
    "PaneControl": "container",
    "HyperlinkControl": "link",
    "CheckBoxControl": "checkbox",
    "RadioButtonControl": "radio",
    "ListItemControl": "list_item",
    "TreeItemControl": "list_item",
    "ToolTipControl": "notification",
    "TextControl": "label",
}

_INTERACTIVE_TYPES = {
    "ButtonControl",
    "SplitButtonControl",
    "MenuItemControl",
    "MenuBarControl",
    "EditControl",
    "DocumentControl",
    "ComboBoxControl",
    "TabItemControl",
    "HyperlinkControl",
    "CheckBoxControl",
    "RadioButtonControl",
    "ListItemControl",
}

_ERROR_KEYWORDS = ("error", "failed", "cannot", "invalid", "not found", "warning", "denied", "unable to")
_DIALOG_CLASSES = {"#32770", "ContentDialog", "TaskDialog"}


def _categorize(control_type: str, name: str, class_name: str) -> str:
    low = (name or "").lower()
    if any(kw in low for kw in _ERROR_KEYWORDS):
        return "error_message"
    if class_name in _DIALOG_CLASSES or "dialog" in (class_name or "").lower():
        return "dialog_box"
    return _CATEGORY_MAP.get(control_type, "other")


def detect_elements(hwnd: int | None = None, *, max_elements: int = 45, time_budget_s: float = 0.7) -> list[dict]:
    """Inspect visible UI elements in the target (or foreground) non-dashboard window via Windows UIA."""
    try:
        import uiautomation as auto
    except ImportError:
        return []

    sw, sh = windows.screen_size()
    target_info = windows.window_info(hwnd) if hwnd else windows.foreground_window()
    if target_info is None or windows.is_dashboard(target_info):
        target_info = windows.previous_non_dashboard_window()
    if target_info is None:
        return []

    elements: list[dict] = []
    started = time.perf_counter()

    try:
        with auto.UIAutomationInitializerInThread():
            root = auto.ControlFromHandle(target_info.hwnd)
            if root is None:
                return []

            queue: deque[tuple[object, int]] = deque([(root, 0)])
            visited = 0
            max_visit = 240

            while queue and len(elements) < max_elements and visited < max_visit:
                if time.perf_counter() - started > time_budget_s:
                    break
                ctrl, depth = queue.popleft()
                visited += 1
                try:
                    rect = ctrl.BoundingRectangle
                    if rect is None:
                        continue
                    w = int(rect.right - rect.left)
                    h = int(rect.bottom - rect.top)
                    if w <= 1 or h <= 1 or rect.right <= 0 or rect.bottom <= 0 or rect.left >= sw or rect.top >= sh:
                        continue
                    ctype = str(getattr(ctrl, "ControlTypeName", "") or "")
                    name = str(getattr(ctrl, "Name", "") or "").strip()[:120]
                    cname = str(getattr(ctrl, "ClassName", "") or "").strip()[:60]
                    enabled = bool(getattr(ctrl, "IsEnabled", True))

                    is_interesting = (
                        depth == 0
                        or ctype in _INTERACTIVE_TYPES
                        or cname in _DIALOG_CLASSES
                        or (ctype == "TextControl" and any(kw in name.lower() for kw in _ERROR_KEYWORDS))
                    )
                    if is_interesting and (name or ctype in ("EditControl", "DocumentControl")):
                        cx = max(1, min(sw - 2, int((rect.left + rect.right) // 2)))
                        cy = max(1, min(sh - 2, int((rect.top + rect.bottom) // 2)))
                        elements.append({
                            "category": _categorize(ctype, name, cname),
                            "control_type": ctype,
                            "name": name or ctype,
                            "class_name": cname,
                            "enabled": enabled,
                            "rect": {
                                "left": max(0, int(rect.left)),
                                "top": max(0, int(rect.top)),
                                "right": min(sw, int(rect.right)),
                                "bottom": min(sh, int(rect.bottom)),
                                "width": w,
                                "height": h,
                            },
                            "center": {"x": cx, "y": cy},
                        })

                    if depth < 5:
                        children = ctrl.GetChildren()
                        for ch in children[:40]:
                            queue.append((ch, depth + 1))
                except Exception:
                    continue
    except Exception as exc:
        log.debug("UIAutomation inspection skipped/failed: %s", exc)

    return elements


def find_element(query: str, *, category: str | None = None, hwnd: int | None = None) -> dict | None:
    """Find the best matching UI element by name substring (and optional category)."""
    q = (query or "").strip().lower()
    if not q:
        return None
    elements = detect_elements(hwnd=hwnd, max_elements=60, time_budget_s=0.9)
    exact = []
    partial = []
    for el in elements:
        if category and el["category"] != category:
            continue
        name = (el.get("name") or "").lower()
        if name == q:
            exact.append(el)
        elif q in name:
            partial.append(el)
    if exact:
        return exact[0]
    if partial:
        return partial[0]
    return None
