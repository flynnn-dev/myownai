"""Keyboard control with key validation and a shortcut safety policy."""
from __future__ import annotations

import ctypes
import threading
import time
from ctypes import wintypes

import pyautogui

VALID_KEYS: frozenset[str] = frozenset(k.lower() for k in pyautogui.KEYBOARD_KEYS)

KEY_ALIASES = {
    "escape": "esc",
    "return": "enter",
    "windows": "win",
    "window": "win",
    "super": "win",
    "cmd": "win",
    "meta": "win",
    "control": "ctrl",
    "ctl": "ctrl",
    "del": "delete",
    "pgup": "pageup",
    "pgdn": "pagedown",
    "page_up": "pageup",
    "page_down": "pagedown",
    "arrowup": "up",
    "arrowdown": "down",
    "arrowleft": "left",
    "arrowright": "right",
    "spacebar": "space",
    " ": "space",
    "option": "alt",
    "ins": "insert",
    "bksp": "backspace",
}

MODIFIERS = {"ctrl", "shift", "alt", "win", "ctrlleft", "ctrlright", "shiftleft", "shiftright", "altleft",
             "altright", "winleft", "winright"}

# Shortcuts that could escape the allowlist (run dialogs, terminals, admin menus) are never allowed.
BLOCKED_HOTKEYS = {
    frozenset({"win", "r"}): "Opens the Run dialog (arbitrary command execution).",
    frozenset({"win", "x"}): "Opens the power-user menu (terminal / admin tools).",
    frozenset({"ctrl", "alt", "delete"}): "Secure attention sequence.",
    frozenset({"ctrl", "shift", "esc"}): "Opens Task Manager.",
    frozenset({"win", "l"}): "Locks the workstation.",
}

# Shortcuts/keys that can destroy work - allowed only with explicit extra confirmation.
DESTRUCTIVE_HOTKEYS = {
    frozenset({"shift", "delete"}): "Permanently deletes the selection without the Recycle Bin.",
    frozenset({"alt", "f4"}): "Closes the active window (unsaved work may be lost).",
    frozenset({"ctrl", "w"}): "Closes the current tab/document.",
    frozenset({"ctrl", "shift", "w"}): "Closes the whole window.",
    frozenset({"ctrl", "d"}): "Deletes the selected file in File Explorer.",
    frozenset({"ctrl", "a"}): "Selects everything (often followed by overwrite/delete).",
}
DESTRUCTIVE_KEYS = {"delete": "Deletes the selection.", "del": "Deletes the selection."}


class InvalidKey(ValueError):
    pass


def normalize_key(key) -> str:
    if not isinstance(key, str) or not key.strip():
        raise InvalidKey("Key names must be non-empty strings.")
    k = key.strip().lower()
    if k != " ":
        k = k.replace(" ", "")
    k = KEY_ALIASES.get(k, k)
    if k not in VALID_KEYS:
        raise InvalidKey(f"'{key}' is not a recognised key name.")
    return k


def _base(k: str) -> str:
    for prefix in ("ctrl", "shift", "alt", "win"):
        if k.startswith(prefix) and k != prefix and k[len(prefix):] in ("left", "right"):
            return prefix
    return k


def hotkey_policy(keys: list[str]) -> tuple[str, str | None]:
    """Return (risk, reason): risk is 'normal', 'destructive' or 'blocked'."""
    combo = frozenset(_base(k) for k in keys)
    if combo in BLOCKED_HOTKEYS:
        return "blocked", BLOCKED_HOTKEYS[combo]
    if combo in DESTRUCTIVE_HOTKEYS:
        return "destructive", DESTRUCTIVE_HOTKEYS[combo]
    return "normal", None


def key_policy(key: str) -> tuple[str, str | None]:
    if key in DESTRUCTIVE_KEYS:
        return "destructive", DESTRUCTIVE_KEYS[key]
    return "normal", None


def validate_text(text, max_chars: int) -> str:
    if not isinstance(text, str):
        raise ValueError("Text must be a string.")
    if not text:
        raise ValueError("Text is empty.")
    if len(text) > max_chars:
        raise ValueError(f"Text is too long ({len(text)} > {max_chars} characters).")
    bad = [c for c in text if ord(c) < 32 and c not in "\n\t"]
    if bad:
        raise ValueError("Text contains control characters.")
    return text.replace("\r\n", "\n").replace("\r", "\n")


# ---------------------------------------------------------------- unicode input
INPUT_KEYBOARD = 1
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_KEYUP = 0x0002


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


_SendInput = ctypes.windll.user32.SendInput
_SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
_SendInput.restype = wintypes.UINT


def _send_unicode_char(ch: str) -> None:
    data = ch.encode("utf-16-le")
    units = [int.from_bytes(data[i:i + 2], "little") for i in range(0, len(data), 2)]
    events = []
    for unit in units:
        events.append(INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE, 0, 0))))
        events.append(INPUT(type=INPUT_KEYBOARD,
                            u=_INPUTUNION(ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0))))
    arr = (INPUT * len(events))(*events)
    if _SendInput(len(events), arr, ctypes.sizeof(INPUT)) != len(events):
        raise OSError("SendInput was blocked (is an elevated window focused?)")


# ----------------------------------------------------------------- operations
def type_text(text: str, interval: float = 0.012, stop_event: threading.Event | None = None,
              before_each=None) -> str:
    """Type text into the focused window. Checks the stop event between characters."""
    typed = 0
    for ch in text:
        if stop_event is not None and stop_event.is_set():
            raise InterruptedError(f"Emergency stop after typing {typed} characters.")
        if before_each is not None and typed % 25 == 0:
            before_each()
        if ch == "\n":
            pyautogui.press("enter", _pause=False)
        elif ch == "\t":
            pyautogui.press("tab", _pause=False)
        else:
            # Unicode injection is layout-independent (works for any keyboard layout and emoji).
            _send_unicode_char(ch)
        typed += 1
        if interval:
            time.sleep(interval)
    return f"Typed {typed} character(s)"


def press(key: str, presses: int = 1) -> str:
    k = normalize_key(key)
    pyautogui.press(k, presses=presses, interval=0.05)
    return f"Pressed {k}" + (f" x{presses}" if presses > 1 else "")


def hotkey(keys: list[str]) -> str:
    norm = [normalize_key(k) for k in keys]
    risk, reason = hotkey_policy(norm)
    if risk == "blocked":
        raise PermissionError(f"Shortcut {'+'.join(norm)} is blocked: {reason}")
    pyautogui.hotkey(*norm, interval=0.05)
    return f"Pressed shortcut {'+'.join(norm)}"
