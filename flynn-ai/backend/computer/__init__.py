"""Windows desktop-control engine for FLYNN.

Importing this package makes the process DPI-aware so that screenshot pixels,
screen size and mouse coordinates all use the same (physical) coordinate space.
"""
from __future__ import annotations

import ctypes
import sys


def _enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


_enable_dpi_awareness()
