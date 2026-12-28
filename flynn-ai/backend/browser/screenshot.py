"""Browser viewport/page screenshot capture."""
from __future__ import annotations

import base64
from datetime import datetime, timezone

from browser.browser_manager import browser_manager


def capture_browser_screenshot(*, full_page: bool = False) -> dict:
    def _do():
        page = browser_manager.active_page_sync()
        data = page.screenshot(type="jpeg", quality=75, full_page=full_page)
        vp = page.viewport_size or {"width": 1280, "height": 800}
        return {
            "image": base64.b64encode(data).decode("ascii"),
            "mime": "image/jpeg",
            "width": vp["width"],
            "height": vp["height"],
            "url": page.url,
            "title": page.title(),
            "bytes": len(data),
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        }

    return browser_manager.run(_do)
