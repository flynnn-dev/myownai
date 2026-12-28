"""Collects, deduplicates, renders, and extracts source pages using Playwright + security checks."""
from __future__ import annotations

import logging
from urllib.parse import urlparse

import httpx

from browser.browser_manager import browser_manager
from browser.browser_security import validate_url
from database import utcnow
from research.content_extractor import extract_source_record
from research.search_engine import normalize_url

log = logging.getLogger("flynn.research.collector")


def _fetch_via_playwright(url: str, *, headless: bool = True) -> tuple[str, str]:
    """Open URL inside an isolated Playwright page on the managed browser thread and return (final_url, html)."""
    def _do():
        browser_manager.ensure_session_sync(headless=headless, persistent=False)
        page = browser_manager._context.new_page()
        page.set_default_timeout(15000)
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=20000)
            try:
                page.wait_for_load_state("networkidle", timeout=3500)
            except Exception:
                pass
            return page.url, page.content()
        finally:
            try:
                page.close()
            except Exception:
                pass

    return browser_manager.run(_do, timeout=30.0)


def _fetch_via_httpx(url: str, *, allow_private: bool = False) -> tuple[str, str]:
    host = (urlparse(url).hostname or "").lower()
    trust_env = host not in ("127.0.0.1", "localhost", "::1")
    with httpx.Client(timeout=15.0, follow_redirects=True, trust_env=trust_env) as client:
        resp = client.get(url, headers={"User-Agent": "FLYNN-AI/3.0 (Research Assistant)"})
        resp.raise_for_status()
        validate_url(str(resp.url), allow_private=allow_private)
        return str(resp.url), resp.text


def collect_sources(
    candidates: list[dict],
    *,
    allowed_domains: list[str] | tuple[str, ...] | None = None,
    allow_private: bool | None = None,
    max_sources: int = 6,
    use_browser: bool = True,
    headless: bool = True,
    cancel_check=None,
) -> dict:
    """Visit candidate URLs, deduplicate, extract structured page intelligence, and record skipped reasons."""
    collected: list[dict] = []
    skipped: list[dict] = []
    seen_norm: set[str] = set()

    for item in candidates:
        if cancel_check and cancel_check():
            break
        if len(collected) >= max_sources:
            break
        raw_url = str(item.get("url") or "").strip()
        if not raw_url:
            continue
        norm = normalize_url(raw_url)
        if norm in seen_norm:
            continue
        seen_norm.add(norm)

        try:
            clean_url = validate_url(raw_url, allowed_domains=allowed_domains, allow_private=allow_private)
        except Exception as exc:
            skipped.append({"url": raw_url, "reason": str(exc)})
            continue

        final_url = clean_url
        html = ""
        try:
            if use_browser:
                final_url, html = _fetch_via_playwright(clean_url, headless=headless)
            else:
                final_url, html = _fetch_via_httpx(clean_url, allow_private=bool(allow_private))
        except Exception as exc:
            # Fallback to direct HTTP read if Playwright fails on static endpoints
            if use_browser:
                try:
                    final_url, html = _fetch_via_httpx(clean_url, allow_private=bool(allow_private))
                except Exception as exc2:
                    skipped.append({"url": clean_url, "reason": f"Failed to load source: {exc2}"})
                    continue
            else:
                skipped.append({"url": clean_url, "reason": f"Failed to load source: {exc}"})
                continue

        # Re-validate final URL after redirects
        try:
            validate_url(final_url, allowed_domains=allowed_domains, allow_private=allow_private)
        except Exception as exc:
            skipped.append({"url": final_url, "reason": str(exc)})
            continue

        record = extract_source_record(
            html,
            final_url,
            accessed_at=utcnow(),
            snippet=str(item.get("snippet") or ""),
        )
        record["normalized_url"] = normalize_url(final_url)
        if not record["title"] and item.get("title"):
            record["title"] = str(item["title"])[:240]
        if record.get("challenge"):
            skipped.append({"url": final_url, "reason": record["challenge"]["message"]})
            continue
        collected.append(record)

    return {"sources": collected, "skipped": skipped}
