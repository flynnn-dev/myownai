"""WindowDetectionService: enumerate visible Windows application windows."""
from __future__ import annotations

from typing import Any

from computer import windows


class WindowDetectionService:
    def list_windows(self) -> list[dict[str, Any]]:
        fg = windows.foreground_window()
        fg_hwnd = fg.hwnd if fg else None
        out: list[dict[str, Any]] = []
        for w in windows.list_windows()[:25]:
            rect = windows.get_window_rect(w.hwnd)
            out.append({
                **w.to_dict(),
                "process": windows._process_name(w.pid),
                "rect": rect,
                "is_active": w.hwnd == fg_hwnd,
                "is_dashboard": windows.is_dashboard(w),
            })
        return out

    def find(self, *, hwnd: int | None = None, query: str | None = None) -> dict[str, Any] | None:
        if hwnd:
            info = windows.window_info(hwnd)
            if not info:
                return None
            return {**info.to_dict(), "process": windows._process_name(info.pid), "rect": windows.get_window_rect(info.hwnd)}
        if query:
            return windows.identify_window(query)
        return windows.identify_window()


window_service = WindowDetectionService()
