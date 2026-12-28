"""Playwright browser facade for FLYNN Stage 2 compatibility, powered by Stage 3 `browser/`."""
from __future__ import annotations

from browser import interaction, navigation, page_reader, screenshot, tab_manager
from browser.browser_manager import browser_manager
from browser.browser_security import is_high_risk_action_text, is_sensitive_field, validate_url

_SENSITIVE_FIELD_RE = __import__("re").compile(
    r"(?i)\b(password|passwd|passcode|pin|cvv|cvc|card.?number|credit.?card|ssn|security.?code|otp|2fa)\b"
)
_PURCHASE_RE = __import__("re").compile(
    r"(?i)\b(buy now|place order|complete purchase|pay now|checkout|confirm payment|submit order)\b"
)


class BrowserController:
    """Thin facade delegating to Stage 3 `browser_manager` and submodules."""

    def open_url(
        self,
        url: str,
        *,
        allowed_domains: list[str] | tuple[str, ...] | None = None,
        headless: bool | None = None,
        allow_private: bool | None = None,
    ) -> dict:
        return navigation.navigate(
            url,
            allowed_domains=allowed_domains,
            allow_private=allow_private,
            headless=headless,
        )

    def read_page(self, max_chars: int = 4000) -> dict:
        return page_reader.read_current_page(max_chars=max_chars)

    def click_element(self, selector: str, *, allow_purchase: bool = False) -> dict:
        return interaction.click(selector, allow_high_risk=allow_purchase)

    def fill_form(self, selector: str, value: str) -> dict:
        return interaction.fill(selector, value)

    def submit_form(self, selector: str | None = None) -> dict:
        return interaction.submit(selector, approved=True)

    def screenshot(self) -> dict:
        return screenshot.capture_browser_screenshot(full_page=False)

    def status(self) -> dict:
        return browser_manager.status()

    def close(self) -> None:
        browser_manager.close()

    # Stage 3 helpers exposed cleanly
    def list_tabs(self) -> dict:
        return tab_manager.list_tabs()

    def new_tab(self, url: str | None = None, **kw) -> dict:
        return tab_manager.new_tab(url, **kw)


browser_controller = BrowserController()
