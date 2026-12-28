"""TaskMonitor: live pause/resume/cancel coordination and WebSocket broadcasts."""
from __future__ import annotations

import threading
from typing import Any

from agent.task_manager import ws_hub
from automation import history


class TaskMonitor:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._controls: dict[int, tuple[threading.Event, threading.Event]] = {}  # (pause_ev, cancel_ev)

    def register(self, task_id: int) -> tuple[threading.Event, threading.Event]:
        pause_ev = threading.Event()  # set = PAUSED
        cancel_ev = threading.Event()  # set = CANCELLED
        with self._lock:
            self._controls[task_id] = (pause_ev, cancel_ev)
        return pause_ev, cancel_ev

    def unregister(self, task_id: int) -> None:
        with self._lock:
            self._controls.pop(task_id, None)

    def pause(self, task_id: int) -> bool:
        with self._lock:
            entry = self._controls.get(task_id)
        if not entry:
            return False
        entry[0].set()
        return True

    def resume(self, task_id: int) -> bool:
        with self._lock:
            entry = self._controls.get(task_id)
        if not entry:
            return False
        entry[0].clear()
        return True

    def cancel(self, task_id: int) -> bool:
        with self._lock:
            entry = self._controls.get(task_id)
        if not entry:
            return False
        entry[1].set()
        entry[0].clear()  # wake up if paused
        return True

    def cancel_all(self) -> int:
        with self._lock:
            items = list(self._controls.values())
        for pause_ev, cancel_ev in items:
            cancel_ev.set()
            pause_ev.clear()
        return len(items)

    def active_count(self) -> int:
        with self._lock:
            return len(self._controls)

    def emit_task(self, task_id: int) -> None:
        task = history.get_task(task_id)
        if task:
            ws_hub.broadcast_sync("automation_task_updated", {"automation_task": task})

    def emit_workflow(self, workflow: dict[str, Any]) -> None:
        ws_hub.broadcast_sync("workflow_updated", {"workflow": workflow})

    def emit_scheduler(self, schedule: dict[str, Any]) -> None:
        ws_hub.broadcast_sync("scheduler_updated", {"schedule": schedule})


task_monitor = TaskMonitor()
