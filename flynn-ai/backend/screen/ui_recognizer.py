"""UIElementRecognizer: Windows UI Automation-first control recognition."""
from __future__ import annotations

from typing import Any

from vision import ui_detector


class UIElementRecognizer:
    def recognize(
        self,
        *,
        hwnd: int | None = None,
        region: dict[str, int] | None = None,
        max_elements: int = 45,
    ) -> list[dict[str, Any]]:
        elements = ui_detector.detect_elements(hwnd=hwnd, max_elements=max_elements)
        if not region:
            return elements
        rx = int(region.get("left", 0))
        ry = int(region.get("top", 0))
        rw = int(region.get("width", 10000))
        rh = int(region.get("height", 10000))
        filtered = []
        for el in elements:
            c = el.get("center") or {}
            cx, cy = int(c.get("x", -1)), int(c.get("y", -1))
            if rx <= cx <= rx + rw and ry <= cy <= ry + rh:
                filtered.append(el)
        return filtered

    def find(self, query: str, *, category: str | None = None, hwnd: int | None = None) -> dict[str, Any] | None:
        return ui_detector.find_element(query, category=category, hwnd=hwnd)


ui_recognizer = UIElementRecognizer()
