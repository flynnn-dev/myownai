"""Browser navigation controls (goto, back, forward, refresh) with challenge detection."""
from __future__ import annotations

from browser.browser_manager import browser_manager
from browser.browser_security import detect_auth_or_captcha, validate_url


def _nav_summary(page, detail: str) -> dict:
    try:
        snippet = page.evaluate("() => (document.body && document.body.innerText) ? document.body.innerText.slice(0, 1500) : ''")
    except Exception:
        snippet = ""
    title = ""
    try:
        title = page.title()
    except Exception:
        pass
    challenge = detect_auth_or_captcha(page.url, title, str(snippet or ""))
    return {
        "url": page.url,
        "title": title,
        "detail": detail,
        "challenge": challenge,
    }


def navigate(
    url: str,
    *,
    allowed_domains: list[str] | tuple[str, ...] | None = None,
    allow_private: bool | None = None,
    headless: bool | None = None,
    persistent: bool | None = None,
) -> dict:
    clean_url = validate_url(url, allowed_domains=allowed_domains, allow_private=allow_private)

    def _do():
        page = browser_manager.ensure_session_sync(headless=headless, persistent=persistent)
        page.goto(clean_url, wait_until="domcontentloaded", timeout=25000)
        return _nav_summary(page, f"Navigated browser to {page.url} (\"{page.title()}\").")

    return browser_manager.run(_do)


def go_back() -> dict:
    def _do():
        page = browser_manager.active_page_sync()
        page.go_back(wait_until="domcontentloaded", timeout=15000)
        return _nav_summary(page, f"Went back to {page.url}.")

    return browser_manager.run(_do)


def go_forward() -> dict:
    def _do():
        page = browser_manager.active_page_sync()
        page.go_forward(wait_until="domcontentloaded", timeout=15000)
        return _nav_summary(page, f"Went forward to {page.url}.")

    return browser_manager.run(_do)


def refresh() -> dict:
    def _do():
        page = browser_manager.active_page_sync()
        page.reload(wait_until="domcontentloaded", timeout=20000)
        return _nav_summary(page, f"Refreshed {page.url}.")

    return browser_manager.run(_do)
