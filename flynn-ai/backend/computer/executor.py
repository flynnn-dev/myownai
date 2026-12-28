"""Approved-task execution engine with emergency stop.

Only tasks that a human approved (status 'approved') can be started, and every
action is re-validated immediately before it runs.
"""
from __future__ import annotations

import logging
import threading
import time

import pyautogui

from computer import applications, keyboard, mouse, screenshot, windows
from computer.actions import validate_action
from database import db, utcnow
from memory.tasks import tasks

log = logging.getLogger("flynn.executor")


class EmergencyStop(Exception):
    pass


class Executor:
    def __init__(self) -> None:
        self.stop_event = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self.current_task_id: int | None = None
        self.current_action: str | None = None
        self.last_stop_at: str | None = None
        self.last_screenshot: dict | None = None
        self.on_finished = None  # callable(task_id) set by the application

    # ------------------------------------------------------------- control
    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, task_id: int) -> None:
        from agent.executor import agent_executor

        with self._lock:
            if self.busy() or agent_executor.busy():
                raise RuntimeError("Another desktop control task is still executing.")
            if not tasks.transition(task_id, ("approved",), "running"):
                raise PermissionError("Only approved tasks can be executed.")
            self.stop_event.clear()
            self.current_task_id = task_id
            self._thread = threading.Thread(target=self._run, args=(task_id,), name=f"flynn-task-{task_id}",
                                            daemon=True)
            self._thread.start()

    def emergency_stop(self, source: str = "api") -> dict:
        was_running = self.busy()
        task_id = self.current_task_id
        self.stop_event.set()
        self.last_stop_at = utcnow()
        db.audit("emergency_stop", source=source, task_id=task_id, was_running=was_running)
        log.warning("EMERGENCY STOP from %s (task=%s)", source, task_id)
        if self._thread is not None:
            self._thread.join(timeout=3)
        return {"stopped": was_running, "task_id": task_id, "at": self.last_stop_at}

    def status(self) -> dict:
        return {
            "busy": self.busy(),
            "current_task_id": self.current_task_id,
            "current_action": self.current_action,
            "last_stop_at": self.last_stop_at,
        }

    # ----------------------------------------------------------- execution
    def _check_stop(self) -> None:
        if self.stop_event.is_set():
            raise EmergencyStop("Emergency stop activated.")

    def _run(self, task_id: int) -> None:
        task = tasks.get(task_id)
        ctx: dict = {"target_hwnd": None, "target_pid": None}
        current_id: int | None = None
        db.audit("task_execution_started", task_id=task_id)
        try:
            for action in task["actions"] if task else []:
                self._check_stop()
                current_id = action["id"]
                checked = validate_action({"type": action["type"], "params": action["params"],
                                           "description": action["description"]})
                if not checked["valid"]:
                    raise ValueError(f"Re-validation failed: {checked['validation_error']}")
                self.current_action = checked["description"]
                tasks.update_action(current_id, status="running", started_at=utcnow())
                result = self._perform(checked, ctx)
                tasks.update_action(current_id, status="completed", result=result, finished_at=utcnow())
                db.audit("action_executed", task_id=task_id, action_id=current_id, type=checked["type"],
                         params=_audit_params(checked), result=result)
                current_id = None
                time.sleep(0.15)
            tasks.set_status(task_id, "completed")
            db.audit("task_completed", task_id=task_id)
        except (EmergencyStop, InterruptedError, pyautogui.FailSafeException) as exc:
            msg = str(exc) if not isinstance(exc, pyautogui.FailSafeException) else \
                "PyAutoGUI fail-safe triggered (mouse moved to a screen corner)."
            if current_id is not None:
                tasks.update_action(current_id, status="stopped", error=msg, finished_at=utcnow())
            tasks.cancel_remaining(task_id, "Cancelled by emergency stop")
            tasks.set_status(task_id, "stopped", msg)
            db.audit("task_stopped", task_id=task_id, reason=msg)
        except Exception as exc:
            msg = str(exc) or type(exc).__name__
            log.exception("Task %s failed", task_id)
            if current_id is not None:
                tasks.update_action(current_id, status="failed", error=msg, finished_at=utcnow())
            tasks.cancel_remaining(task_id, "Cancelled because a previous step failed")
            tasks.set_status(task_id, "failed", msg)
            db.audit("task_failed", task_id=task_id, error=msg)
        finally:
            self.current_task_id = None
            self.current_action = None
            if self.on_finished is not None:
                try:
                    self.on_finished(task_id)
                except Exception:
                    log.exception("on_finished callback failed")

    # ------------------------------------------------------- focus safety
    def _set_target(self, ctx: dict, info: windows.WindowInfo | None) -> None:
        if info and not windows.is_dashboard(info):
            ctx["target_hwnd"], ctx["target_pid"] = info.hwnd, info.pid

    def _ensure_keyboard_target(self, ctx: dict) -> None:
        """Make sure keystrokes go to the intended window - never to FLYNN itself."""
        fg = windows.foreground_window()
        target = ctx.get("target_hwnd")
        if target is None:
            if fg is None or windows.is_dashboard(fg):
                prev = windows.previous_non_dashboard_window()
                if prev is None:
                    raise RuntimeError("No window to type into. Open an application first.")
                if not windows.focus_window(prev.hwnd):
                    raise RuntimeError(f"Could not focus \"{prev.title}\" to type into it.")
                self._set_target(ctx, prev)
            else:
                self._set_target(ctx, fg)
            return
        if fg and fg.hwnd == target:
            return
        if fg and not windows.is_dashboard(fg) and fg.pid == ctx.get("target_pid"):
            self._set_target(ctx, fg)  # a dialog of the same app (e.g. Save As) - follow it
            return
        if not windows.focus_window(target):
            raise RuntimeError("The target window lost focus and could not be re-focused. "
                               "Stopped to avoid typing into the wrong window.")

    def _guard_focus(self, ctx: dict):
        def check():
            fg = windows.foreground_window()
            if fg is None or fg.hwnd != ctx.get("target_hwnd"):
                raise RuntimeError("Focus moved to another window while typing - stopped for safety.")
        return check

    # ----------------------------------------------------------- dispatch
    def _perform(self, action: dict, ctx: dict) -> str:
        t, p = action["type"], action["params"]

        if t == "open_app":
            msg, win, focused = applications.open_app(p["app"])
            if win is None or not focused:
                raise RuntimeError(msg)
            self._set_target(ctx, win)
            return msg

        if t == "type_text":
            self._ensure_keyboard_target(ctx)
            return keyboard.type_text(p["text"], interval=p.get("interval", 0.012), stop_event=self.stop_event,
                                      before_each=self._guard_focus(ctx))

        if t == "press_key":
            self._ensure_keyboard_target(ctx)
            result = keyboard.press(p["key"], p.get("presses", 1))
            time.sleep(0.25)
            self._set_target(ctx, windows.foreground_window())
            return result

        if t == "hotkey":
            self._ensure_keyboard_target(ctx)
            result = keyboard.hotkey(p["keys"])
            time.sleep(0.3)
            self._set_target(ctx, windows.foreground_window())
            return result

        if t == "mouse_move":
            return mouse.move(p["x"], p["y"])

        if t in ("click", "double_click"):
            if t == "click":
                result = mouse.click(p.get("x"), p.get("y"), p.get("button", "left"))
            else:
                result = mouse.double_click(p.get("x"), p.get("y"))
            time.sleep(0.25)
            self._set_target(ctx, windows.foreground_window())
            return result

        if t == "scroll":
            return mouse.scroll(p["amount"], p.get("x"), p.get("y"))

        if t == "wait":
            if self.stop_event.wait(p["seconds"]):
                raise EmergencyStop("Emergency stop activated.")
            return f"Waited {p['seconds']}s"

        if t == "screenshot":
            shot = screenshot.capture(max_width=1600)
            self.last_screenshot = shot
            return f"Captured screenshot ({shot['width']}x{shot['height']})"

        raise ValueError(f"Unsupported action type '{t}'.")


def _audit_params(action: dict) -> dict:
    params = dict(action["params"])
    if "text" in params:  # don't duplicate long typed text into the audit log
        text = params["text"]
        params["text"] = text if len(text) <= 200 else text[:200] + f"... ({len(text)} chars)"
    return params


executor = Executor()
