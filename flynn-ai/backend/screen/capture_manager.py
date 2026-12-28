"""ScreenCaptureManager: explicit desktop, window, and region capture with stop-sharing cleanup."""
from __future__ import annotations

import time
import uuid
from typing import Any

from computer import screenshot, windows
from screen.window_service import window_service
from vision import image_processor


class ScreenCaptureManager:
    def __init__(self) -> None:
        self.sharing_active: bool = False
        self._captures: dict[str, dict[str, Any]] = {}
        self.last_capture_id: str | None = None

    def has_cached_image(self) -> bool:
        return bool(self._captures)

    def clear_cache(self) -> None:
        self._captures.clear()
        self.last_capture_id = None

    def stop_sharing(self) -> dict[str, Any]:
        self.sharing_active = False
        count = len(self._captures)
        self.clear_cache()
        return {"sharing_active": False, "cleared_captures": count}

    def get_capture(self, capture_id: str | None = None) -> dict[str, Any] | None:
        cid = capture_id or self.last_capture_id
        if not cid:
            return None
        return self._captures.get(cid)

    def capture(
        self,
        *,
        mode: str = "desktop",
        hwnd: int | None = None,
        window_query: str | None = None,
        region: dict[str, int] | None = None,
        max_width: int | None = 1280,
        quality: int = 76,
    ) -> dict[str, Any]:
        mode_k = (mode or "desktop").lower().strip()
        if mode_k not in ("desktop", "window", "region"):
            raise ValueError("Capture mode must be 'desktop', 'window', or 'region'.")
        full_img = screenshot.grab().convert("RGB")
        sw, sh = full_img.size
        ox, oy = 0, 0
        target_win = None

        if mode_k == "window":
            target_win = window_service.find(hwnd=hwnd, query=window_query)
            if not target_win or not target_win.get("rect"):
                raise ValueError("Could not locate requested window for capture.")
            r = target_win["rect"]
            left = max(0, min(sw - 1, int(r["left"])))
            top = max(0, min(sh - 1, int(r["top"])))
            right = max(left + 1, min(sw, int(r["right"])))
            bottom = max(top + 1, min(sh, int(r["bottom"])))
            crop = full_img.crop((left, top, right, bottom))
            ox, oy = left, top
        elif mode_k == "region":
            if not region:
                raise ValueError("Region capture requires {left, top, width, height}.")
            left = max(0, min(sw - 1, int(region.get("left", 0))))
            top = max(0, min(sh - 1, int(region.get("top", 0))))
            rw = max(1, int(region.get("width", sw)))
            rh = max(1, int(region.get("height", sh)))
            right = max(left + 1, min(sw, left + rw))
            bottom = max(top + 1, min(sh, top + rh))
            crop = full_img.crop((left, top, right, bottom))
            ox, oy = left, top
        else:
            crop = full_img

        encoded = image_processor.resize_for_ai(crop, max_width=max_width, quality=quality)
        cid = f"cap_{uuid.uuid4().hex[:10]}"
        cap = {
            "capture_id": cid,
            "mode": mode_k,
            "captured_at": time.time(),
            "timestamp": encoded["timestamp"],
            "screen_width": sw,
            "screen_height": sh,
            "offset_x": ox,
            "offset_y": oy,
            "width": encoded["width"],
            "height": encoded["height"],
            "image_width": encoded["image_width"],
            "image_height": encoded["image_height"],
            "scale_x": encoded["scale_x"],
            "scale_y": encoded["scale_y"],
            "bytes": encoded["bytes"],
            "mime": encoded["mime"],
            "image": encoded["image"],
            "window": target_win,
        }
        # Retain at most 3 recent captures in RAM.
        if len(self._captures) >= 3:
            oldest = next(iter(self._captures))
            self._captures.pop(oldest, None)
        self._captures[cid] = cap
        self.last_capture_id = cid
        self.sharing_active = True
        return cap

    def status(self) -> dict[str, Any]:
        last = self.get_capture()
        return {
            "sharing_active": self.sharing_active,
            "cached_captures": len(self._captures),
            "last_capture": (
                {k: v for k, v in last.items() if k != "image"} if last else None
            ),
        }


screen_capture_manager = ScreenCaptureManager()
