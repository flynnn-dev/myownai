"""Opt-in WakeWordService (never secretly records when disabled)."""
from __future__ import annotations

import re
from typing import Any


class WakeWordService:
    def check(self, transcript: str, *, wake_word: str = "hey flynn", enabled: bool = False) -> dict[str, Any]:
        text = (transcript or "").strip()
        if not enabled:
            return {"enabled": False, "detected": True, "wake_word": wake_word, "command_text": text}
        phrase = (wake_word or "hey flynn").strip()
        if not phrase:
            return {"enabled": True, "detected": True, "wake_word": "", "command_text": text}
        pattern = re.compile(rf"^\s*{re.escape(phrase)}[\s,.:;!\-]*", re.IGNORECASE)
        m = pattern.match(text)
        if m:
            cmd = text[m.end():].strip()
            return {"enabled": True, "detected": True, "wake_word": phrase, "command_text": cmd}
        # Secondary match anywhere near the start ("okay hey flynn ...")
        idx = text.lower().find(phrase.lower())
        if 0 <= idx <= 20:
            cmd = text[idx + len(phrase):].lstrip(" ,.:;!-").strip()
            return {"enabled": True, "detected": True, "wake_word": phrase, "command_text": cmd}
        return {"enabled": True, "detected": False, "wake_word": phrase, "command_text": ""}


wake_word_service = WakeWordService()
