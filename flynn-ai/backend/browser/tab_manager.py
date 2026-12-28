"""Browser tab management (list, open, switch, close)."""
from __future__ import annotations

from browser.browser_manager import browser_manager
from browser.browser_security import validate_url


def list_tabs() -> dict:
    def _do():
        pages = browser_manager._live_pages()
        active = min(browser_manager._active_index, max(0, len(pages) - 1)) if pages else 0
        tabs = []
        for idx, p in enumerate(pages):
            tabs.append({
                "index": idx,
                "active": idx == active,
                "url": p.url,
                "title": p.title(),
            })
        return {"tabs": tabs, "active_tab": active}

    if browser_manager._context is None:
        return {"tabs": [], "active_tab": 0}
    return browser_manager.run(_do, timeout=10.0)


def new_tab(
    url: str | None = None,
    *,
    allowed_domains: list[str] | tuple[str, ...] | None = None,
    allow_private: bool | None = None,
    headless: bool | None = None,
    persistent: bool | None = None,
) -> dict:
    clean = validate_url(url, allowed_domains=allowed_domains, allow_private=allow_private) if url else None

    def _do():
        browser_manager.ensure_session_sync(headless=headless, persistent=persistent)
        page = browser_manager._context.new_page()
        page.set_default_timeout(15000)
        pages = browser_manager._live_pages()
        browser_manager._active_index = len(pages) - 1
        if clean:
            page.goto(clean, wait_until="domcontentloaded", timeout=25000)
        return {
            "index": browser_manager._active_index,
            "url": page.url,
            "title": page.title(),
            "tabs": [{"index": i, "active": i == browser_manager._active_index, "url": p.url, "title": p.title()}
                     for i, p in enumerate(pages)],
        }

    return browser_manager.run(_do)


def switch_tab(index: int) -> dict:
    def _do():
        pages = browser_manager._live_pages()
        if not pages:
            raise RuntimeError("No open browser tabs.")
        if not 0 <= index < len(pages):
            raise ValueError(f"Tab index {index} out of range (0-{len(pages) - 1}).")
        browser_manager._active_index = index
        page = pages[index]
        try:
            page.bring_to_front()
        except Exception:
            pass
        return {
            "index": index,
            "url": page.url,
            "title": page.title(),
            "tabs": [{"index": i, "active": i == index, "url": p.url, "title": p.title()}
                     for i, p in enumerate(pages)],
        }

    return browser_manager.run(_do)


def close_tab(index: int | None = None) -> dict:
    def _do():
        pages = browser_manager._live_pages()
        if not pages:
            raise RuntimeError("No open browser tabs.")
        target = browser_manager._active_index if index is None else index
        if not 0 <= target < len(pages):
            raise ValueError(f"Tab index {target} out of range (0-{len(pages) - 1}).")
        pages[target].close()
        remaining = browser_manager._live_pages()
        if not remaining:
            browser_manager._active_index = 0
            return {"closed": target, "tabs": [], "active_tab": 0}
        browser_manager._active_index = min(browser_manager._active_index, len(remaining) - 1)
        return {
            "closed": target,
            "active_tab": browser_manager._active_index,
            "tabs": [{"index": i, "active": i == browser_manager._active_index, "url": p.url, "title": p.title()}
                     for i, p in enumerate(remaining)],
        }

    return browser_manager.run(_do)
