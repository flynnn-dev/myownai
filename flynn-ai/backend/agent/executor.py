"""Autonomous OBSERVE -> PLAN -> ACT -> VERIFY -> RECOVER execution engine."""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable

import pyautogui

from agent import recovery
from agent.task_state import TaskCancelled, TaskControl
from agent.task_validator import compute_params_hash, validate_agent_step
from browser import download_manager, interaction, navigation, page_reader, screenshot as b_shot, tab_manager
from browser.browser_manager import browser_manager
from computer import applications, clipboard, keyboard, mouse, screenshot, verifier, windows
from computer.browser import browser_controller
from computer.executor import executor as stage1_executor
from config import config
from database import db, utcnow
from memory import agent_memory
from memory.settings import settings_store
from vision import image_processor, screen_context, ui_detector, visual_memory

log = logging.getLogger("flynn.agent.executor")

# Steps that visibly alter UI and therefore warrant a fresh observation after execution.
_UI_CHANGE_TYPES = {
    "open_app",
    "click",
    "double_click",
    "hotkey",
    "press_key",
    "window_activate",
    "window_resize",
    "browser_open",
    "browser_click",
    "browser_submit",
    "browser_new_tab",
    "browser_back",
    "browser_forward",
    "browser_refresh",
    "browser_select",
}


class AgentExecutor:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self.current_task_id: int | None = None
        self.current_step_desc: str | None = None
        self.controls: dict[int, TaskControl] = {}
        self.on_event: Callable[[str, dict], None] | None = None
        self.on_completed: Callable[[int], None] | None = None

    def busy(self) -> bool:
        return (self._thread is not None and self._thread.is_alive()) or stage1_executor.busy()

    def status(self) -> dict:
        ctrl = self.controls.get(self.current_task_id) if self.current_task_id else None
        return {
            "busy": self.busy(),
            "current_task_id": self.current_task_id,
            "current_step": self.current_step_desc,
            "paused": ctrl.paused if ctrl else False,
        }

    def _emit(self, event_type: str, payload: dict) -> None:
        if self.on_event is not None:
            try:
                self.on_event(event_type, payload)
            except Exception:
                log.exception("Agent event callback failed")

    def start(self, task_id: int, steps: list[dict], *, goal: str) -> None:
        with self._lock:
            if self.busy():
                raise RuntimeError("Another desktop control task is already executing.")
            ctrl = TaskControl()
            self.controls[task_id] = ctrl
            self.current_task_id = task_id
            self._thread = threading.Thread(
                target=self._run_task,
                args=(task_id, steps, goal, ctrl),
                name=f"flynn-agent-{task_id}",
                daemon=True,
            )
            self._thread.start()

    def pause(self, task_id: int) -> bool:
        ctrl = self.controls.get(task_id)
        if not ctrl:
            return False
        ctrl.pause()
        db.execute("UPDATE tasks SET paused=1, updated_at=? WHERE id=?", (utcnow(), task_id))
        agent_memory.log_execution(task_id, "SYSTEM", "Task paused by user.")
        self._emit("task_updated", {"task_id": task_id, "paused": True})
        return True

    def resume(self, task_id: int) -> bool:
        ctrl = self.controls.get(task_id)
        if not ctrl:
            return False
        ctrl.resume()
        db.execute("UPDATE tasks SET paused=0, updated_at=? WHERE id=?", (utcnow(), task_id))
        agent_memory.log_execution(task_id, "SYSTEM", "Task resumed by user.")
        self._emit("task_updated", {"task_id": task_id, "paused": False})
        return True

    def stop(self, task_id: int | None = None, source: str = "api") -> dict:
        tid = task_id or self.current_task_id
        ctrl = self.controls.get(tid) if tid else None
        was_running = self._thread is not None and self._thread.is_alive()
        if ctrl:
            ctrl.stop()
        db.audit("agent_emergency_stop", source=source, task_id=tid, was_running=was_running)
        if self._thread is not None and self._thread.is_alive() and (task_id is None or task_id == self.current_task_id):
            self._thread.join(timeout=4)
        return {"stopped": was_running, "task_id": tid}

    # ------------------------------------------------------------ task loop
    def _run_task(self, task_id: int, steps: list[dict], goal: str, ctrl: TaskControl) -> None:
        settings = settings_store.get_settings()
        allowed_domains = settings.get("browser_allowed_domains") or list(config.browser_allowed_domains)
        headless = bool(settings.get("browser_headless", config.browser_headless))
        max_steps = min(len(steps), int(settings.get("agent_max_steps", config.agent_max_steps)))
        task_deadline = time.monotonic() + config.agent_task_timeout

        ctx: dict = {"target_hwnd": None, "target_pid": None, "last_shot_b64": None}
        current_step_id: int | None = None

        db.execute(
            "UPDATE tasks SET status='EXECUTING', paused=0, error=NULL, updated_at=? WHERE id=?",
            (utcnow(), task_id),
        )
        agent_memory.log_execution(task_id, "SYSTEM", f"Started autonomous task: {goal}")
        self._emit("task_updated", {"task_id": task_id, "status": "EXECUTING"})

        try:
            for idx, step in enumerate(steps[:max_steps]):
                ctrl.check_or_wait()
                if time.monotonic() > task_deadline:
                    raise TimeoutError(f"Task exceeded {config.agent_task_timeout:.0f}s timeout.")

                current_step_id = step["id"]
                self.current_step_desc = step["description"]
                db.execute(
                    "UPDATE tasks SET current_step_index=?, status='EXECUTING', updated_at=? WHERE id=?",
                    (idx + 1, utcnow(), task_id),
                )

                # Enforce parameter-bound approval before executing every step.
                live_step = db.query_one("SELECT * FROM task_steps WHERE id=?", (current_step_id,))
                if not live_step:
                    raise RuntimeError(f"Step #{current_step_id} missing from database.")
                checked = validate_agent_step(
                    {
                        "action_type": live_step["action_type"],
                        "params": step["params"],
                        "description": live_step["description"],
                        "expected_result": live_step["expected_result"],
                        "validation_condition": live_step["validation_condition"],
                        "max_retries": live_step["max_retries"],
                    },
                    allowed_domains=allowed_domains,
                )
                if not checked["valid"]:
                    raise PermissionError(f"Step validation failed: {checked['validation_error']}")

                expected_hash = compute_params_hash(checked["action_type"], checked["params"])
                if not live_step["approved"] or live_step["approved_hash"] != expected_hash:
                    raise PermissionError(
                        "Step parameters were modified or unapproved. Approval is bound to exact parameters."
                    )

                # OBSERVE (pre-step application context)
                pre_ctx = screen_context.capture_context(include_image=False)
                active_app = (
                    pre_ctx["active_window"].get("process") or pre_ctx["active_window"].get("title")
                    if pre_ctx.get("active_window")
                    else None
                )
                if active_app:
                    db.execute("UPDATE tasks SET current_app=?, updated_at=? WHERE id=?", (active_app, utcnow(), task_id))
                agent_memory.log_execution(
                    task_id, "OBSERVE", f"Step {idx + 1}/{max_steps} context: {active_app or 'Desktop'}",
                    step_id=current_step_id,
                )

                # ACT -> VERIFY -> RECOVER loop (max retries enforced)
                max_retries = min(2, int(live_step["max_retries"]))
                attempt = 0
                runtime_params = dict(checked["params"])
                step_started = utcnow()
                db.execute(
                    "UPDATE task_steps SET status='EXECUTING', started_at=? WHERE id=?",
                    (step_started, current_step_id),
                )
                self._emit("step_updated", {"task_id": task_id, "step_id": current_step_id, "status": "EXECUTING"})

                while True:
                    ctrl.check_or_wait()
                    try:
                        agent_memory.log_execution(
                            task_id, "ACT", f"Executing: {checked['description']}", step_id=current_step_id
                        )
                        exec_msg = self._execute_step(
                            checked["action_type"],
                            runtime_params,
                            ctx,
                            ctrl,
                            allowed_domains=allowed_domains,
                            headless=headless,
                        )

                        # VERIFY
                        db.execute(
                            "UPDATE tasks SET status='VERIFYING', updated_at=? WHERE id=?",
                            (utcnow(), task_id),
                        )
                        db.execute(
                            "UPDATE task_steps SET status='VERIFYING' WHERE id=?",
                            (current_step_id,),
                        )
                        self._emit(
                            "step_updated",
                            {"task_id": task_id, "step_id": current_step_id, "status": "VERIFYING"},
                        )

                        post_obs = None
                        if checked["action_type"] in _UI_CHANGE_TYPES:
                            post_ctx = screen_context.capture_context(include_image=True)
                            diff_ratio = image_processor.image_diff_ratio(
                                ctx.get("last_shot_b64"),
                                post_ctx["screenshot"]["image"] if post_ctx.get("screenshot") else None,
                            )
                            if post_ctx.get("screenshot"):
                                ctx["last_shot_b64"] = post_ctx["screenshot"]["image"]
                            post_obs = visual_memory.save_observation(
                                source="post_step",
                                context=post_ctx,
                                summary=f"After {checked['description']} (change={diff_ratio})",
                                task_id=task_id,
                                step_id=current_step_id,
                            )
                            new_app = (
                                post_ctx["active_window"].get("process") or post_ctx["active_window"].get("title")
                                if post_ctx.get("active_window")
                                else active_app
                            )
                            if new_app:
                                db.execute(
                                    "UPDATE tasks SET current_app=?, updated_at=? WHERE id=?",
                                    (new_app, utcnow(), task_id),
                                )
                            self._emit(
                                "observation_created",
                                {"task_id": task_id, "observation_id": post_obs.get("id"), "active_app": new_app},
                            )

                        verified, verify_detail = self._verify_step(
                            checked["action_type"],
                            runtime_params,
                            checked["validation_condition"],
                            exec_msg,
                        )
                        if not verified:
                            raise RuntimeError(f"Verification failed: {verify_detail}")

                        agent_memory.log_execution(
                            task_id, "VERIFY", verify_detail, step_id=current_step_id
                        )
                        db.execute(
                            "UPDATE task_steps SET status='COMPLETED', result=?, retry_count=?, finished_at=? WHERE id=?",
                            (verify_detail, attempt, utcnow(), current_step_id),
                        )
                        db.audit(
                            "agent_step_completed",
                            task_id=task_id,
                            step_id=current_step_id,
                            action_type=checked["action_type"],
                            retries=attempt,
                        )
                        self._emit(
                            "step_updated",
                            {"task_id": task_id, "step_id": current_step_id, "status": "COMPLETED",
                             "result": verify_detail},
                        )
                        break

                    except TaskCancelled:
                        raise
                    except Exception as exc:
                        err_msg = str(exc) or type(exc).__name__
                        if attempt >= max_retries:
                            raise RuntimeError(err_msg) from exc

                        attempt += 1
                        rec = recovery.attempt_recovery(
                            {"action_type": checked["action_type"], "params": runtime_params},
                            err_msg,
                            ctx,
                        )
                        agent_memory.log_execution(
                            task_id,
                            "RECOVER",
                            f"Retry {attempt}/{max_retries}: {rec['note']}",
                            step_id=current_step_id,
                            level="recovery",
                        )
                        db.execute(
                            "UPDATE task_steps SET retry_count=?, recovery_note=? WHERE id=?",
                            (attempt, rec["note"], current_step_id),
                        )
                        self._emit(
                            "recovery_notice",
                            {"task_id": task_id, "step_id": current_step_id, "attempt": attempt,
                             "max_retries": max_retries, "note": rec["note"]},
                        )
                        if not rec["should_retry"]:
                            raise RuntimeError(rec["note"]) from exc
                        if rec.get("updated_params"):
                            runtime_params = rec["updated_params"]

                current_step_id = None
                time.sleep(0.15)

            summary = f"Completed all {max_steps} step(s) for: {goal}"
            db.execute(
                "UPDATE tasks SET status='COMPLETED', paused=0, result_summary=?, updated_at=? WHERE id=?",
                (summary[:1500], utcnow(), task_id),
            )
            agent_memory.log_execution(task_id, "SYSTEM", summary)
            db.audit("agent_task_completed", task_id=task_id, steps=max_steps)
            self._emit("task_updated", {"task_id": task_id, "status": "COMPLETED", "result_summary": summary})

        except (TaskCancelled, pyautogui.FailSafeException) as exc:
            msg = (
                "PyAutoGUI fail-safe triggered (mouse moved to a screen corner)."
                if isinstance(exc, pyautogui.FailSafeException)
                else str(exc)
            )
            if current_step_id is not None:
                db.execute(
                    "UPDATE task_steps SET status='CANCELLED', error=?, finished_at=? WHERE id=?",
                    (msg, utcnow(), current_step_id),
                )
            db.execute(
                "UPDATE task_steps SET status='CANCELLED', error='Cancelled by user stop' "
                "WHERE task_id=? AND status IN ('PENDING', 'WAITING_APPROVAL', 'PLANNING')",
                (task_id,),
            )
            db.execute(
                "UPDATE tasks SET status='CANCELLED', paused=0, error=?, updated_at=? WHERE id=?",
                (msg, utcnow(), task_id),
            )
            agent_memory.log_execution(task_id, "SYSTEM", msg, step_id=current_step_id, level="warn")
            db.audit("agent_task_cancelled", task_id=task_id, reason=msg)
            self._emit("task_updated", {"task_id": task_id, "status": "CANCELLED", "error": msg})

        except Exception as exc:
            msg = str(exc) or type(exc).__name__
            log.exception("Autonomous task %s failed", task_id)
            if current_step_id is not None:
                db.execute(
                    "UPDATE task_steps SET status='FAILED', error=?, finished_at=? WHERE id=?",
                    (msg, utcnow(), current_step_id),
                )
            db.execute(
                "UPDATE task_steps SET status='CANCELLED', error='Skipped because a previous step failed' "
                "WHERE task_id=? AND status IN ('PENDING', 'WAITING_APPROVAL', 'PLANNING')",
                (task_id,),
            )
            db.execute(
                "UPDATE tasks SET status='FAILED', paused=0, error=?, updated_at=? WHERE id=?",
                (msg, utcnow(), task_id),
            )
            agent_memory.log_execution(task_id, "SYSTEM", f"Task failed: {msg}", step_id=current_step_id, level="error")
            db.audit("agent_task_failed", task_id=task_id, error=msg)
            self._emit("task_updated", {"task_id": task_id, "status": "FAILED", "error": msg})

        finally:
            self.current_task_id = None
            self.current_step_desc = None
            self.controls.pop(task_id, None)
            if self.on_completed is not None:
                try:
                    self.on_completed(task_id)
                except Exception:
                    log.exception("on_completed hook failed")

    # ------------------------------------------------------- step dispatch
    def _set_target(self, ctx: dict, info: windows.WindowInfo | None) -> None:
        if info and not windows.is_dashboard(info):
            ctx["target_hwnd"], ctx["target_pid"] = info.hwnd, info.pid

    def _ensure_keyboard_target(self, ctx: dict) -> None:
        fg = windows.foreground_window()
        target = ctx.get("target_hwnd")
        if target is None:
            if fg is None or windows.is_dashboard(fg):
                prev = windows.previous_non_dashboard_window()
                if prev is None:
                    raise RuntimeError("No target window to receive keyboard input.")
                if not windows.focus_window(prev.hwnd):
                    raise RuntimeError(f"Could not focus \"{prev.title}\".")
                self._set_target(ctx, prev)
            else:
                self._set_target(ctx, fg)
            return
        if fg and fg.hwnd == target:
            return
        if fg and not windows.is_dashboard(fg) and fg.pid == ctx.get("target_pid"):
            self._set_target(ctx, fg)
            return
        if not windows.focus_window(target):
            raise RuntimeError("Target window lost focus and could not be re-focused.")

    def _guard_focus(self, ctx: dict):
        def check():
            fg = windows.foreground_window()
            if fg is None or fg.hwnd != ctx.get("target_hwnd"):
                raise RuntimeError("Focus moved unexpectedly while typing.")
        return check

    def _execute_step(
        self,
        atype: str,
        p: dict,
        ctx: dict,
        ctrl: TaskControl,
        *,
        allowed_domains: list[str] | tuple[str, ...],
        headless: bool,
    ) -> str:
        if atype == "open_app":
            msg, win, focused = applications.open_app(p["app"])
            if win is None or not focused:
                raise RuntimeError(msg)
            self._set_target(ctx, win)
            return msg

        if atype == "type_text":
            self._ensure_keyboard_target(ctx)
            return keyboard.type_text(
                p["text"], interval=p.get("interval", 0.012), stop_event=ctrl.stop_event,
                before_each=self._guard_focus(ctx),
            )

        if atype == "press_key":
            self._ensure_keyboard_target(ctx)
            res = keyboard.press(p["key"], p.get("presses", 1))
            time.sleep(0.25)
            self._set_target(ctx, windows.foreground_window())
            return res

        if atype == "hotkey":
            self._ensure_keyboard_target(ctx)
            res = keyboard.hotkey(p["keys"])
            time.sleep(0.35)
            self._set_target(ctx, windows.foreground_window())
            return res

        if atype == "mouse_move":
            return mouse.move(p["x"], p["y"])

        if atype in ("click", "double_click"):
            x, y = p.get("x"), p.get("y")
            if p.get("ui_target") and (x is None or y is None):
                el = ui_detector.find_element(p["ui_target"])
                if not el:
                    raise RuntimeError(f"Could not find UI element '{p['ui_target']}'.")
                x, y = el["center"]["x"], el["center"]["y"]
            res = mouse.click(x, y, p.get("button", "left")) if atype == "click" else mouse.double_click(x, y)
            time.sleep(0.25)
            self._set_target(ctx, windows.foreground_window())
            return res

        if atype == "scroll":
            return mouse.scroll(p["amount"], p.get("x"), p.get("y"))

        if atype == "wait":
            if ctrl.stop_event.wait(p["seconds"]):
                raise TaskCancelled("Stopped while waiting.")
            return f"Waited {p['seconds']}s"

        if atype == "screenshot":
            shot = screenshot.capture(max_width=config.vision_max_width)
            return f"Captured screenshot ({shot['width']}x{shot['height']})"

        if atype == "observe":
            obs_ctx = screen_context.capture_context(include_image=True)
            obs = visual_memory.save_observation(
                source="vision",
                context=obs_ctx,
                summary=screen_context.format_context_summary(obs_ctx)[:600],
            )
            return f"Observed desktop (observation #{obs.get('id')})"

        if atype == "window_activate":
            win = windows.activate_window(p["target"])
            self._set_target(ctx, win)
            return f"Activated window \"{win.title}\""

        if atype == "window_resize":
            info = windows.resize_window(p.get("target"), p["width"], p["height"], p.get("x"), p.get("y"))
            return f"Resized \"{info['title']}\" to {info['rect']['width']}x{info['rect']['height']}"

        if atype == "window_identify":
            info = windows.identify_window(p.get("target"))
            if not info:
                raise RuntimeError("No matching window found.")
            return f"Window \"{info['title']}\" ({info['process'] or info['class_name']})"

        if atype == "clipboard_get":
            txt = clipboard.get_clipboard()
            return f"Clipboard ({len(txt)} chars): {txt[:120]}"

        if atype == "clipboard_set":
            return clipboard.set_clipboard(p["text"])

        if atype == "verify_app":
            res = verifier.verify_app_open(p["app"])
            if not res["verified"]:
                raise RuntimeError(res["detail"])
            return res["detail"]

        if atype == "verify_file":
            res = verifier.verify_file_exists(p["path"], min_bytes=p.get("min_bytes", 0), contains=p.get("contains"))
            if not res["verified"]:
                raise RuntimeError(res["detail"])
            return res["detail"]

        if atype == "verify_ui":
            el = ui_detector.find_element(p["name"], category=p.get("category"))
            if not el:
                raise RuntimeError(f"UI element '{p['name']}' is not currently visible.")
            return f"Verified UI element '{el['name']}' at ({el['center']['x']}, {el['center']['y']})"

        if atype == "browser_open":
            return browser_controller.open_url(p["url"], allowed_domains=allowed_domains, headless=headless)["detail"]

        if atype == "browser_read":
            info = browser_controller.read_page()
            return f"{info['detail']} | URL: {info['url']}"

        if atype == "browser_click":
            return browser_controller.click_element(p["selector"], allow_purchase=True)["detail"]

        if atype == "browser_fill":
            return browser_controller.fill_form(p["selector"], p["value"])["detail"]

        if atype == "browser_submit":
            return browser_controller.submit_form(p.get("selector"))["detail"]

        if atype == "browser_screenshot":
            shot = browser_controller.screenshot()
            return f"Captured browser screenshot of {shot['url']} ({shot['width']}x{shot['height']})"

        if atype == "browser_new_tab":
            res = tab_manager.new_tab(p.get("url"), allowed_domains=allowed_domains, headless=headless)
            return f"Opened tab #{res['index']} ({res['url']})"

        if atype == "browser_switch_tab":
            res = tab_manager.switch_tab(p["index"])
            return f"Switched to tab #{res['index']} ({res['url']})"

        if atype == "browser_close_tab":
            res = tab_manager.close_tab(p.get("index"))
            return f"Closed tab #{res['closed']}"

        if atype == "browser_back":
            return navigation.go_back()["detail"]

        if atype == "browser_forward":
            return navigation.go_forward()["detail"]

        if atype == "browser_refresh":
            return navigation.refresh()["detail"]

        if atype == "browser_select":
            return interaction.select_option(p["selector"], p["value"])["detail"]

        if atype == "browser_scroll":
            return interaction.scroll(p.get("direction", "down"), p.get("amount", 600))["detail"]

        if atype == "browser_download":
            dl = download_manager.download_file(
                p["url"],
                confirm_executable=bool(p.get("confirm_executable", False)),
                allowed_domains=allowed_domains,
            )
            return f"Downloaded {dl['filename']} ({dl['size_bytes']} bytes) to {dl['file_path']}"

        raise ValueError(f"Unsupported action_type '{atype}'.")

    # --------------------------------------------------------- verification
    def _verify_step(self, atype: str, params: dict, cond: str, exec_msg: str) -> tuple[bool, str]:
        if atype in ("verify_app", "verify_file", "verify_ui"):
            return True, exec_msg

        if cond.startswith("app_open:"):
            app = cond.split(":", 1)[1].strip() or params.get("app", "")
            res = verifier.verify_app_open(app)
            return res["verified"], res["detail"]

        if cond.startswith("file_exists:"):
            path = cond.split(":", 1)[1].strip() or params.get("path", "")
            res = verifier.verify_file_exists(path, min_bytes=params.get("min_bytes", 0))
            return res["verified"], res["detail"]

        if cond.startswith("window_title:"):
            sub = cond.split(":", 1)[1].strip()
            res = verifier.verify_window_title(sub)
            return res["verified"], res["detail"]

        if cond.startswith("ui_visible:"):
            name = cond.split(":", 1)[1].strip()
            el = ui_detector.find_element(name)
            return (True, f"UI element '{name}' visible") if el else (False, f"UI element '{name}' not visible")

        if cond == "browser_loaded":
            st = browser_controller.status()
            return (True, exec_msg) if st.get("open") else (False, "Browser page did not remain open")

        return True, exec_msg


agent_executor = AgentExecutor()
