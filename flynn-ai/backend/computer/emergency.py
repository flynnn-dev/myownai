"""System-wide emergency-stop hotkey (works even when the dashboard is not focused).

Default: Ctrl+Alt+Esc. Falls back to Ctrl+Shift+F12 if that combination is
already taken by another program.
"""
from __future__ import annotations

import ctypes
import logging
import threading
from ctypes import wintypes

log = logging.getLogger("flynn.hotkey")

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000
VK_ESCAPE, VK_F12 = 0x1B, 0x7B
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012
CANDIDATES = [
    ("Ctrl+Alt+Esc", MOD_CONTROL | MOD_ALT, VK_ESCAPE),
    ("Ctrl+Shift+F12", MOD_CONTROL | MOD_SHIFT, VK_F12),
]


class EmergencyHotkey:
    def __init__(self, on_trigger) -> None:
        self.on_trigger = on_trigger
        self.combo: str | None = None
        self.error: str | None = None
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="flynn-hotkey", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2)

    def stop(self) -> None:
        if self._thread_id:
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)

    def _loop(self) -> None:
        user32 = ctypes.windll.user32
        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        for idx, (name, mods, vk) in enumerate(CANDIDATES, start=1):
            if user32.RegisterHotKey(None, idx, mods | MOD_NOREPEAT, vk):
                self.combo = name
                break
        if not self.combo:
            self.error = "Could not register an emergency-stop hotkey (combinations in use)."
            log.warning(self.error)
            self._ready.set()
            return
        log.info("Emergency stop hotkey registered: %s", self.combo)
        self._ready.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                try:
                    self.on_trigger()
                except Exception:
                    log.exception("Emergency stop handler failed")
        for idx in range(1, len(CANDIDATES) + 1):
            user32.UnregisterHotKey(None, idx)
