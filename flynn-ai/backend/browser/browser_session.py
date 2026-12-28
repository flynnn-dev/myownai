"""Browser session & profile lifecycle helpers.

Supports:
- Isolated ephemeral browser contexts (default for automated browsing/research)
- Persistent local profile directory (`config.browser_profile_dir`) so users can
  sign in manually once and retain their own local session without exposing
  cookies or credentials to the AI model.
"""
from __future__ import annotations

from pathlib import Path

from config import config


def ensure_profile_dir(profile_dir: Path | None = None) -> Path:
    target = (profile_dir or config.browser_profile_dir).resolve()
    target.mkdir(parents=True, exist_ok=True)
    return target


def launch_browser_instance(playwright, *, headless: bool, persistent: bool, profile_dir: Path | None = None):
    """Launch Chromium using installed Chrome, Edge, or Playwright Chromium."""
    last_err = None
    for channel in ("chrome", "msedge", None):
        try:
            if persistent:
                prof = ensure_profile_dir(profile_dir)
                kwargs = {
                    "user_data_dir": str(prof),
                    "headless": headless,
                    "viewport": {"width": 1280, "height": 800},
                    "accept_downloads": True,
                }
                if channel:
                    kwargs["channel"] = channel
                context = playwright.chromium.launch_persistent_context(**kwargs)
                return None, context, channel or "chromium"
            opts = {"headless": headless}
            if channel:
                opts["channel"] = channel
            browser = playwright.chromium.launch(**opts)
            context = browser.new_context(viewport={"width": 1280, "height": 800}, accept_downloads=True)
            return browser, context, channel or "chromium"
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Could not launch Playwright browser: {last_err}")
