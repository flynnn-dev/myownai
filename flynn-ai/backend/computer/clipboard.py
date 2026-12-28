"""Safe clipboard reading and writing for FLYNN."""
from __future__ import annotations

import pyperclip

from memory.conversation import redact_secrets


def get_clipboard(max_chars: int = 4000) -> str:
    text = pyperclip.paste() or ""
    if not isinstance(text, str):
        text = str(text)
    if len(text) > max_chars:
        text = text[:max_chars] + f"... [truncated {len(text) - max_chars} chars]"
    return redact_secrets(text)


def set_clipboard(text: str, max_chars: int = 10000) -> str:
    if not isinstance(text, str):
        raise ValueError("Clipboard text must be a string.")
    if len(text) > max_chars:
        raise ValueError(f"Clipboard text exceeds {max_chars} characters.")
    pyperclip.copy(text)
    return f"Copied {len(text)} character(s) to clipboard"
