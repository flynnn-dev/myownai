"""Thread-safe Playwright browser manager for FLYNN Stage 3."""
from __future__ import annotations

import queue
import threading
from concurrent.futures import Future

from browser.browser_session import launch_browser_instance
from config import config


class BrowserManager:
    """Owns the Playwright sync runtime on a single dedicated worker thread."""

    def __init__(self) -> None:
        self._queue: queue.Queue[tuple | None] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._playwright = None
        self._browser = None
        self._context = None
        self._active_index: int = 0
        self._headless: bool = config.browser_headless
        self._persistent: bool = False
        self._engine: str = "chromium"

    def _ensure_worker(self) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._worker, name="flynn-browser", daemon=True)
                self._thread.start()

    def run(self, fn, *args, timeout: float = 45.0, **kwargs):
        self._ensure_worker()
        fut: Future = Future()
        self._queue.put((fn, args, kwargs, fut))
        return fut.result(timeout=timeout)

    def _worker(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                self._shutdown_sync()
                break
            fn, args, kwargs, fut = item
            try:
                fut.set_result(fn(*args, **kwargs))
            except Exception as exc:
                fut.set_exception(exc)

    def _live_pages(self) -> list:
        if self._context is None:
            return []
        try:
            return [p for p in self._context.pages if not p.is_closed()]
        except Exception:
            return []

    def _is_connected(self) -> bool:
        if self._context is None:
            return False
        if self._browser is not None:
            try:
                return bool(self._browser.is_connected())
            except Exception:
                return False
        return len(self._live_pages()) >= 0

    def ensure_session_sync(self, *, headless: bool | None = None, persistent: bool | None = None):
        from playwright.sync_api import sync_playwright

        want_headless = self._headless if headless is None else headless
        want_persistent = self._persistent if persistent is None else persistent

        if self._context is not None and (
            not self._is_connected()
            or (headless is not None and self._headless != want_headless)
            or (persistent is not None and self._persistent != want_persistent)
        ):
            self._shutdown_sync()

        if self._playwright is None:
            self._playwright = sync_playwright().start()

        if self._context is None:
            browser, context, engine = launch_browser_instance(
                self._playwright,
                headless=want_headless,
                persistent=want_persistent,
            )
            self._browser = browser
            self._context = context
            self._headless = want_headless
            self._persistent = want_persistent
            self._engine = engine

        pages = self._live_pages()
        if not pages:
            page = self._context.new_page()
            page.set_default_timeout(15000)
            pages = [page]
            self._active_index = 0
        elif self._active_index >= len(pages):
            self._active_index = len(pages) - 1

        page = pages[self._active_index]
        page.set_default_timeout(15000)
        return page

    def active_page_sync(self):
        pages = self._live_pages()
        if not pages:
            raise RuntimeError("Browser session is not open. Launch or navigate first.")
        if self._active_index >= len(pages):
            self._active_index = len(pages) - 1
        return pages[self._active_index]

    def _shutdown_sync(self) -> None:
        for obj in (self._context, self._browser):
            if obj is not None:
                try:
                    obj.close()
                except Exception:
                    pass
        if self._playwright is not None:
            try:
                self._playwright.stop()
            except Exception:
                pass
        self._context = None
        self._browser = None
        self._playwright = None
        self._active_index = 0

    # ----------------------------------------------------------- public API
    def launch(self, *, headless: bool | None = None, persistent: bool = False) -> dict:
        def _do():
            page = self.ensure_session_sync(headless=headless, persistent=persistent)
            return {
                "open": True,
                "engine": self._engine,
                "headless": self._headless,
                "persistent": self._persistent,
                "active_tab": self._active_index,
                "tab_count": len(self._live_pages()),
                "url": page.url,
                "title": page.title(),
            }

        return self.run(_do)

    def status(self) -> dict:
        if self._context is None:
            return {
                "open": False,
                "engine": self._engine,
                "headless": self._headless,
                "persistent": self._persistent,
                "active_tab": 0,
                "tab_count": 0,
                "url": None,
                "title": None,
            }

        def _do():
            pages = self._live_pages()
            if not pages:
                return {
                    "open": False,
                    "engine": self._engine,
                    "headless": self._headless,
                    "persistent": self._persistent,
                    "active_tab": 0,
                    "tab_count": 0,
                    "url": None,
                    "title": None,
                }
            idx = min(self._active_index, len(pages) - 1)
            p = pages[idx]
            return {
                "open": True,
                "engine": self._engine,
                "headless": self._headless,
                "persistent": self._persistent,
                "active_tab": idx,
                "tab_count": len(pages),
                "url": p.url,
                "title": p.title(),
            }

        try:
            return self.run(_do, timeout=10.0)
        except Exception:
            return {"open": False, "engine": self._engine, "headless": self._headless,
                    "persistent": self._persistent, "active_tab": 0, "tab_count": 0, "url": None, "title": None}

    def close(self) -> dict:
        if self._thread and self._thread.is_alive():
            self._queue.put(None)
            self._thread.join(timeout=5)
        return {"open": False}


browser_manager = BrowserManager()
