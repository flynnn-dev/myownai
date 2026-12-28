"""VisualActionMapper: grounds suggested actions in UIA controls or recent screenshot coordinates."""
from __future__ import annotations

import time
from typing import Any

from computer import mouse
from vision import image_processor


class VisualActionMapper:
    MAX_CAPTURE_AGE_S = 60.0
    MIN_SENSITIVE_CONFIDENCE = 0.75

    def map_target(
        self,
        target_name: str,
        *,
        capture: dict[str, Any] | None = None,
        elements: list[dict[str, Any]] | None = None,
        fallback_xy: tuple[float, float] | None = None,
        confidence: float = 0.8,
        sensitive: bool = False,
    ) -> dict[str, Any]:
        q = (target_name or "").strip().lower()
        # 1. Prefer Windows UI Automation control match.
        for el in (elements or []):
            name = str(el.get("name") or "").lower()
            if q and (name == q or q in name):
                c = el.get("center") or {}
                x, y = mouse.validate_point(c.get("x", 0), c.get("y", 0))
                return {
                    "grounded": True,
                    "method": "uia_control",
                    "x": x,
                    "y": y,
                    "control": el,
                    "confidence": max(confidence, 0.9),
                    "requires_approval": True if sensitive else False,
                }
        # 2. Fallback to recent screenshot coordinate mapping.
        if capture is None or fallback_xy is None:
            return {
                "grounded": False,
                "method": "ungrounded",
                "reason": "No matching UI Automation element or grounded screenshot coordinate available.",
                "confidence": 0.0,
                "requires_approval": True,
            }
        age = time.time() - float(capture.get("captured_at", 0))
        if age > self.MAX_CAPTURE_AGE_S:
            return {
                "grounded": False,
                "method": "stale_screenshot",
                "reason": f"Screenshot is {age:.1f}s old (> {self.MAX_CAPTURE_AGE_S:.0f}s limit). Capture a fresh screen first.",
                "confidence": 0.0,
                "requires_approval": True,
            }
        if sensitive and confidence < self.MIN_SENSITIVE_CONFIDENCE:
            return {
                "grounded": False,
                "method": "low_confidence_blocked",
                "reason": f"Refusing sensitive visual action at confidence {confidence:.2f} (< {self.MIN_SENSITIVE_CONFIDENCE:.2f}).",
                "confidence": confidence,
                "requires_approval": True,
            }
        local_x, local_y = image_processor.map_to_screen(
            fallback_xy[0],
            fallback_xy[1],
            width=int(capture["width"]),
            height=int(capture["height"]),
            image_width=int(capture["image_width"]),
            image_height=int(capture["image_height"]),
        )
        sx, sy = mouse.validate_point(local_x + int(capture.get("offset_x", 0)), local_y + int(capture.get("offset_y", 0)))
        return {
            "grounded": True,
            "method": "screenshot_coordinates",
            "x": sx,
            "y": sy,
            "capture_id": capture.get("capture_id"),
            "confidence": confidence,
            "requires_approval": True,
        }


visual_action_mapper = VisualActionMapper()
