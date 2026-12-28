"""Semantic DOM interaction engine for FLYNN Stage 3."""
from __future__ import annotations

from browser.browser_manager import browser_manager
from browser.browser_security import (
    detect_auth_or_captcha,
    is_high_risk_action_text,
    is_sensitive_field,
)


def _locate_semantic(page, selector: str):
    """Prefer semantic ARIA roles/labels/placeholders/text over raw CSS selectors."""
    s = selector.strip()
    if s.startswith("role="):
        parts = s[5:].split(":", 1)
        role = parts[0].strip()
        name = parts[1].strip() if len(parts) > 1 else None
        return page.get_by_role(role, name=name).first if name else page.get_by_role(role).first
    if s.startswith("text="):
        return page.get_by_text(s[5:], exact=False).first
    if s.startswith("label="):
        return page.get_by_label(s[6:]).first
    if s.startswith("placeholder="):
        return page.get_by_placeholder(s[12:]).first

    # Explicit CSS/attribute selectors
    if s.startswith(("#", ".", "[")) or ">>" in s or "=" in s or s.split(" ")[0] in (
        "a", "button", "input", "textarea", "select", "form", "div", "span"
    ):
        return page.locator(s).first

    for candidate in (
        page.get_by_role("button", name=s),
        page.get_by_role("link", name=s),
        page.get_by_label(s),
        page.get_by_placeholder(s),
    ):
        try:
            if candidate.count() > 0:
                return candidate.first
        except Exception:
            continue
    return page.get_by_text(s, exact=False).first


def click(selector: str, *, allow_high_risk: bool = False) -> dict:
    if not selector or not selector.strip():
        raise ValueError("Selector or accessible element name is required.")
    if not allow_high_risk and is_high_risk_action_text(selector):
        raise PermissionError("Purchase, publish, or submission actions require explicit approval.")

    def _do():
        page = browser_manager.active_page_sync()
        loc = _locate_semantic(page, selector)
        loc.wait_for(state="visible", timeout=8000)
        txt = ""
        try:
            txt = (loc.inner_text(timeout=1500) or "").strip()
        except Exception:
            pass
        if not allow_high_risk and is_high_risk_action_text(txt):
            raise PermissionError(f"Blocked high-risk button '{txt}' without explicit approval.")
        loc.click(timeout=8000)
        try:
            page.wait_for_load_state("domcontentloaded", timeout=6000)
        except Exception:
            pass
        challenge = detect_auth_or_captcha(page.url, page.title(), "")
        return {"url": page.url, "title": page.title(), "detail": f"Clicked '{selector}' on {page.url}.",
                "challenge": challenge}

    return browser_manager.run(_do)


def fill(selector: str, value: str) -> dict:
    if not selector or not selector.strip():
        raise ValueError("Field selector or label is required.")
    if is_sensitive_field(selector):
        raise PermissionError("Password, PIN, OTP, and payment inputs require direct user entry.")

    def _do():
        page = browser_manager.active_page_sync()
        loc = _locate_semantic(page, selector)
        loc.wait_for(state="visible", timeout=8000)
        input_type = (loc.get_attribute("type") or "").lower()
        input_meta = " ".join(
            str(loc.get_attribute(attr) or "") for attr in ("name", "id", "aria-label", "placeholder", "autocomplete")
        )
        if input_type == "password" or is_sensitive_field(input_meta):
            raise PermissionError("Password and sensitive payment inputs cannot be filled automatically.")
        loc.fill(value, timeout=8000)
        return {"url": page.url, "detail": f"Filled '{selector}' ({len(value)} chars)."}

    return browser_manager.run(_do)


def select_option(selector: str, value: str) -> dict:
    if not selector or not selector.strip():
        raise ValueError("Select element selector or label is required.")
    if not value:
        raise ValueError("Option value or label is required.")

    def _do():
        page = browser_manager.active_page_sync()
        loc = _locate_semantic(page, selector)
        loc.wait_for(state="visible", timeout=8000)
        matched = None
        try:
            matched = loc.evaluate(
                """(el, val) => {
                    const opts = Array.from(el.options || []);
                    const exact = opts.find(o => o.value === val || o.text.trim() === val);
                    if (exact) return exact.value;
                    const low = String(val).toLowerCase();
                    const ci = opts.find(o => o.value.toLowerCase() === low || o.text.trim().toLowerCase() === low);
                    return ci ? ci.value : null;
                }""",
                value,
            )
        except Exception:
            matched = None
        if matched is not None:
            selected = loc.select_option(value=matched, timeout=5000)
        else:
            try:
                selected = loc.select_option(value=value, timeout=3000)
            except Exception:
                selected = loc.select_option(label=value, timeout=3000)
        return {"url": page.url, "selected": selected, "detail": f"Selected '{value}' in '{selector}'."}

    return browser_manager.run(_do)


def scroll(direction: str = "down", amount: int = 600) -> dict:
    delta = abs(int(amount or 600))
    if direction.lower() == "up":
        delta = -delta

    def _do():
        page = browser_manager.active_page_sync()
        page.mouse.wheel(0, delta)
        return {"url": page.url, "delta_y": delta, "detail": f"Scrolled {'up' if delta < 0 else 'down'} {abs(delta)}px."}

    return browser_manager.run(_do)


def submit(selector: str | None = None, *, approved: bool = False) -> dict:
    if not approved:
        raise PermissionError("Form submission is a sensitive action and requires explicit approval.")

    def _do():
        page = browser_manager.active_page_sync()
        if selector and selector.strip():
            loc = _locate_semantic(page, selector)
            loc.wait_for(state="visible", timeout=8000)
            loc.click(timeout=8000)
        else:
            page.keyboard.press("Enter")
        try:
            page.wait_for_load_state("domcontentloaded", timeout=8000)
        except Exception:
            pass
        return {"url": page.url, "title": page.title(), "detail": f"Submitted form; now at {page.url}."}

    return browser_manager.run(_do)
