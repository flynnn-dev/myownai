"""Mouse control with strict coordinate validation."""
from __future__ import annotations

import pyautogui

from computer.windows import screen_size

pyautogui.FAILSAFE = True  # slamming the mouse into a screen corner aborts automation
pyautogui.PAUSE = 0.05

BUTTONS = ("left", "right", "middle")


class InvalidCoordinates(ValueError):
    pass


def validate_point(x, y) -> tuple[int, int]:
    if isinstance(x, bool) or isinstance(y, bool):
        raise InvalidCoordinates("Coordinates must be numbers.")
    try:
        xi, yi = int(round(float(x))), int(round(float(y)))
    except (TypeError, ValueError) as exc:
        raise InvalidCoordinates("Coordinates must be numbers.") from exc
    w, h = screen_size()
    if not (0 <= xi < w and 0 <= yi < h):
        raise InvalidCoordinates(f"({xi}, {yi}) is outside the screen (0-{w - 1}, 0-{h - 1}).")
    # Exact corners trigger PyAutoGUI's fail-safe; keep one pixel away.
    xi = min(max(xi, 1), w - 2)
    yi = min(max(yi, 1), h - 2)
    return xi, yi


def position() -> tuple[int, int]:
    p = pyautogui.position()
    return int(p.x), int(p.y)


def move(x: int, y: int, duration: float = 0.25) -> str:
    x, y = validate_point(x, y)
    pyautogui.moveTo(x, y, duration=duration)
    return f"Moved cursor to ({x}, {y})"


def click(x: int | None = None, y: int | None = None, button: str = "left", clicks: int = 1) -> str:
    if button not in BUTTONS:
        raise ValueError(f"Unknown mouse button '{button}'.")
    if x is not None and y is not None:
        x, y = validate_point(x, y)
        pyautogui.click(x, y, clicks=clicks, interval=0.08, button=button)
    else:
        x, y = position()
        pyautogui.click(clicks=clicks, interval=0.08, button=button)
    kind = "Double-clicked" if clicks == 2 else "Clicked"
    return f"{kind} {button} button at ({x}, {y})"


def double_click(x: int | None = None, y: int | None = None) -> str:
    return click(x, y, "left", clicks=2)


def scroll(amount: int, x: int | None = None, y: int | None = None) -> str:
    amount = int(amount)
    if x is not None and y is not None:
        x, y = validate_point(x, y)
        pyautogui.scroll(amount * 120, x=x, y=y)
    else:
        pyautogui.scroll(amount * 120)
    direction = "up" if amount > 0 else "down"
    return f"Scrolled {direction} {abs(amount)} step(s)"
