"""Autonomous task statuses, risk levels, and runtime pause/stop primitives."""
from __future__ import annotations

import threading

AGENT_STATUSES = (
    "PENDING",
    "PLANNING",
    "WAITING_APPROVAL",
    "EXECUTING",
    "VERIFYING",
    "COMPLETED",
    "FAILED",
    "CANCELLED",
)

ACTIVE_AGENT_STATUSES = ("PLANNING", "EXECUTING", "VERIFYING")

RISK_LOW = 1
RISK_MODERATE = 2
RISK_HIGH = 3

RISK_LABELS = {
    RISK_LOW: "Low Risk",
    RISK_MODERATE: "Moderate Risk",
    RISK_HIGH: "High Risk",
}


class TaskCancelled(Exception):
    pass


class TaskControl:
    """Thread-safe pause, resume, and emergency-stop signal for a running autonomous task."""

    def __init__(self) -> None:
        self.stop_event = threading.Event()
        self.resume_event = threading.Event()
        self.resume_event.set()  # not paused initially

    @property
    def paused(self) -> bool:
        return not self.resume_event.is_set()

    def pause(self) -> None:
        self.resume_event.clear()

    def resume(self) -> None:
        self.resume_event.set()

    def stop(self) -> None:
        self.stop_event.set()
        self.resume_event.set()

    def check_or_wait(self) -> None:
        if self.stop_event.is_set():
            raise TaskCancelled("Task stopped by user.")
        while not self.resume_event.is_set():
            if self.stop_event.wait(0.15):
                raise TaskCancelled("Task stopped while paused.")
