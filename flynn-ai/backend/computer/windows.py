"""Thin ctypes wrappers around the Win32 window APIs FLYNN needs."""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from dataclasses import dataclass

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
try:
    dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
    dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
except Exception:
    dwmapi = None

kernel32.GetCurrentThreadId.restype = wintypes.DWORD

EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetWindow.restype = wintypes.HWND
user32.IsWindow.argtypes = [wintypes.HWND]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.MoveWindow.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.BOOL]
user32.IsZoomed.argtypes = [wintypes.HWND]

SW_RESTORE = 9
GW_HWNDNEXT = 2
GW_OWNER = 4
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
VK_MENU = 0x12
KEYEVENTF_KEYUP = 0x0002

# The browser tab title of the FLYNN dashboard; used so FLYNN never types into itself.
DASHBOARD_TITLE_MARKER = "FLYNN AI"


@dataclass
class WindowInfo:
    hwnd: int
    title: str
    class_name: str
    pid: int

    def to_dict(self) -> dict:
        return {"hwnd": self.hwnd, "title": self.title, "class_name": self.class_name, "pid": self.pid}


def _title(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _pid(hwnd: int) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def window_info(hwnd: int | None) -> WindowInfo | None:
    if not hwnd or not user32.IsWindow(hwnd):
        return None
    return WindowInfo(int(hwnd), _title(hwnd), _class(hwnd), _pid(hwnd))


def _is_app_window(hwnd: int) -> bool:
    if not user32.IsWindowVisible(hwnd):
        return False
    if user32.GetWindow(hwnd, GW_OWNER):
        return False
    if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
        return False
    if dwmapi is not None:
        cloaked = wintypes.DWORD(0)
        # Skip UWP/virtual-desktop windows suspended or cloaked by DWM.
        if dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0 and cloaked.value:
            return False
    return bool(_title(hwnd))


def list_windows() -> list[WindowInfo]:
    """Visible top-level application windows in Z-order (topmost first)."""
    result: list[WindowInfo] = []

    def callback(hwnd, _lparam):
        if _is_app_window(hwnd):
            result.append(WindowInfo(int(hwnd), _title(hwnd), _class(hwnd), _pid(hwnd)))
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    return result


def foreground_window() -> WindowInfo | None:
    return window_info(user32.GetForegroundWindow())


def is_dashboard(info: WindowInfo | None) -> bool:
    return bool(info and DASHBOARD_TITLE_MARKER.lower() in info.title.lower())


def focus_window(hwnd: int, timeout: float = 1.5) -> bool:
    """Bring a window to the foreground, working around Windows' foreground lock."""
    if not user32.IsWindow(hwnd):
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    if user32.GetForegroundWindow() == hwnd:
        return True

    fg = user32.GetForegroundWindow()
    cur_thread = kernel32.GetCurrentThreadId()
    fg_thread = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = False
    try:
        if fg_thread and fg_thread != cur_thread:
            attached = bool(user32.AttachThreadInput(cur_thread, fg_thread, True))
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(cur_thread, fg_thread, False)

    deadline = time.time() + timeout
    while time.time() < deadline:
        if user32.GetForegroundWindow() == hwnd:
            return True
        time.sleep(0.05)

    if user32.GetForegroundWindow() == hwnd:
        return True

    # Fallback: a synthetic ALT tap grants this process foreground rights.
    user32.keybd_event(VK_MENU, 0, 0, 0)
    user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
    user32.SetForegroundWindow(hwnd)
    deadline = time.time() + timeout
    while time.time() < deadline:
        if user32.GetForegroundWindow() == hwnd:
            return True
        time.sleep(0.05)
    return False


def previous_non_dashboard_window() -> WindowInfo | None:
    """The top-most app window that is not the FLYNN dashboard (i.e. what the user was using)."""
    for info in list_windows():
        if not is_dashboard(info):
            return info
    return None


def screen_size() -> tuple[int, int]:
    return int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))


def get_window_rect(hwnd: int) -> dict[str, int] | None:
    if not hwnd or not user32.IsWindow(hwnd):
        return None
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return {
        "left": int(rect.left),
        "top": int(rect.top),
        "right": int(rect.right),
        "bottom": int(rect.bottom),
        "width": max(0, int(rect.right - rect.left)),
        "height": max(0, int(rect.bottom - rect.top)),
    }


def _process_name(pid: int) -> str:
    try:
        import psutil
        return psutil.Process(pid).name()
    except Exception:
        return ""


def find_window(query: str) -> WindowInfo | None:
    """Find the topmost non-dashboard window matching a title substring or app name."""
    q = (query or "").strip().lower()
    if not q:
        return previous_non_dashboard_window()
    for info in list_windows():
        if is_dashboard(info):
            continue
        if q in info.title.lower() or q in info.class_name.lower() or q in _process_name(info.pid).lower():
            return info
    return None


def activate_window(query: str | None = None) -> WindowInfo:
    info = find_window(query or "")
    if info is None:
        raise RuntimeError(f"No matching window found for '{query}'." if query else "No active application window found.")
    if not focus_window(info.hwnd):
        raise RuntimeError(f"Windows refused to activate window '{info.title}'.")
    return info


def resize_window(query: str | None, width: int, height: int, x: int | None = None, y: int | None = None) -> dict:
    sw, sh = screen_size()
    w = max(240, min(int(width), sw))
    h = max(180, min(int(height), sh))
    info = find_window(query or "")
    if info is None:
        raise RuntimeError(f"No window found matching '{query}'." if query else "No window to resize.")
    if user32.IsIconic(info.hwnd) or user32.IsZoomed(info.hwnd):
        user32.ShowWindow(info.hwnd, SW_RESTORE)
    cur = get_window_rect(info.hwnd) or {"left": 80, "top": 60}
    nx = max(0, min(int(cur["left"] if x is None else x), max(0, sw - w)))
    ny = max(0, min(int(cur["top"] if y is None else y), max(0, sh - h)))
    if not user32.MoveWindow(info.hwnd, nx, ny, w, h, True):
        raise RuntimeError(f"Failed to resize window '{info.title}'.")
    focus_window(info.hwnd)
    return {
        **info.to_dict(),
        "process": _process_name(info.pid),
        "rect": get_window_rect(info.hwnd),
    }


def identify_window(query: str | None = None) -> dict | None:
    info = find_window(query) if query else foreground_window()
    if info is None:
        info = previous_non_dashboard_window()
    if info is None:
        return None
    return {
        **info.to_dict(),
        "process": _process_name(info.pid),
        "rect": get_window_rect(info.hwnd),
        "is_dashboard": is_dashboard(info),
    }
