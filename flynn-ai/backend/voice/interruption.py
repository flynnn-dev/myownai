"""VoiceInterruptionHandler: immediate cancellation of active voice output/sessions."""
from __future__ import annotations

import threading
import time
from typing import Any

from agent.task_manager import ws_hub
from database import db


class VoiceInterruptionHandler:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[str, threading.Event] = {}
        self.last_interrupt_at: float | None = None
        self.interrupt_count: int = 0

    def register(self, session_uid: str) -> threading.Event:
        with self._lock:
            ev = threading.Event()
            self._events[session_uid] = ev
            return ev

    def interrupt(self, session_uid: str | None = None, reason: str = "user") -> dict[str, Any]:
        cancelled: list[str] = []
        with self._lock:
            targets = [session_uid] if session_uid else list(self._events.keys())
            for uid in targets:
                ev = self._events.get(uid)
                if ev is not None:
                    ev.set()
                    cancelled.append(uid)
            self.last_interrupt_at = time.time()
            self.interrupt_count += 1
        db.audit("voice_interrupted", session_uid=session_uid, reason=reason, cancelled=cancelled)
        ws_hub.broadcast_sync("voice_interrupted", {"session_uid": session_uid, "reason": reason})
        return {"interrupted": True, "cancelled_sessions": cancelled, "reason": reason, "count": self.interrupt_count}


voice_interruption = VoiceInterruptionHandler()
