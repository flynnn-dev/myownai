"""ProactiveMonitor: polls ONLY explicitly configured system/task/folder events.

Never monitors keystrokes, private communications, microphone activity, or screen content.
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Any

import psutil

from config import config
from database import db
from proactive.notifier import notification_manager
from proactive.preferences import get_preferences

log = logging.getLogger("flynn.proactive")


class ProactiveMonitor:
    def __init__(self, interval_s: float | None = None) -> None:
        self.interval_s = max(2.0, float(interval_s or config.proactive_poll_interval))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._seen_auto_fail: set[int] = set()
        self._seen_test_fail: set[int] = set()
        self._seen_sched_runs: dict[int, int] = {}
        self._seen_long_cmds: set[str] = set()
        self._prev_running_apps: set[str] = set()
        self._folder_fingerprints: dict[str, tuple[int, float]] = {}
        self._primed = False

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._prime()
        self._thread = threading.Thread(target=self._loop, name="flynn-proactive", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _prime(self) -> None:
        for r in db.query("SELECT id FROM automation_tasks WHERE status='FAILED'"):
            self._seen_auto_fail.add(int(r["id"]))
        for r in db.query("SELECT id FROM test_results WHERE status='failed'"):
            self._seen_test_fail.add(int(r["id"]))
        for r in db.query("SELECT id, run_count FROM scheduled_tasks"):
            self._seen_sched_runs[int(r["id"])] = int(r["run_count"] or 0)
        self._primed = True

    def _loop(self) -> None:
        while not self._stop.wait(self.interval_s):
            try:
                self.check_once()
            except Exception as exc:
                log.debug("Proactive monitor tick error: %s", exc)

    def check_once(self) -> list[dict[str, Any]]:
        if not self._primed:
            self._prime()
        prefs = get_preferences()
        if not prefs.get("enabled", True):
            return []
        emitted: list[dict[str, Any]] = []

        # 1. Automation failures
        for r in db.query("SELECT id, instruction, error FROM automation_tasks WHERE status='FAILED' ORDER BY id DESC LIMIT 10"):
            tid = int(r["id"])
            if tid not in self._seen_auto_fail:
                self._seen_auto_fail.add(tid)
                n = notification_manager.emit(
                    source="automation_failure",
                    category="automation",
                    priority="high",
                    title=f"Automation #{tid} Failed",
                    message=f"{r['instruction'][:120]} — {r.get('error') or 'Unknown error'}",
                    payload={"automation_task_id": tid},
                )
                if n:
                    emitted.append(n)

        # 2. Scheduled task results
        for r in db.query("SELECT id, name, run_count, last_result FROM scheduled_tasks"):
            sid = int(r["id"])
            rc = int(r["run_count"] or 0)
            prev = self._seen_sched_runs.get(sid, 0)
            if rc > prev:
                self._seen_sched_runs[sid] = rc
                n = notification_manager.emit(
                    source="scheduled_task_result",
                    category="scheduler",
                    priority="normal",
                    title=f"Scheduled Task Executed: {r['name']}",
                    message=str(r.get("last_result") or f"Completed run #{rc}."),
                    payload={"scheduled_task_id": sid, "run_count": rc},
                )
                if n:
                    emitted.append(n)

        # 3. Project build/test failures
        for r in db.query("SELECT id, project_id, framework, summary FROM test_results WHERE status='failed' ORDER BY id DESC LIMIT 10"):
            tid = int(r["id"])
            if tid not in self._seen_test_fail:
                self._seen_test_fail.add(tid)
                n = notification_manager.emit(
                    source="build_failure",
                    category="developer",
                    priority="high",
                    title=f"Build/Test Failed ({r['framework']})",
                    message=str(r.get("summary") or f"Test run #{tid} failed in project #{r['project_id']}."),
                    payload={"test_result_id": tid, "project_id": r["project_id"]},
                )
                if n:
                    emitted.append(n)

        # 4. Explicitly watched app crashes/exits
        watched = {str(a).strip().lower() for a in (prefs.get("watched_apps") or []) if str(a).strip()}
        if watched:
            current_running = set()
            for p in psutil.process_iter(["name"]):
                try:
                    nm = (p.info["name"] or "").lower()
                    if any(w in nm for w in watched):
                        current_running.add(nm)
                except Exception:
                    continue
            for stopped_app in sorted(self._prev_running_apps - current_running):
                n = notification_manager.emit(
                    source="app_crash",
                    category="application",
                    priority="high",
                    title=f"Watched Application Stopped: {stopped_app}",
                    message=f"'{stopped_app}' is no longer running.",
                    payload={"app": stopped_app},
                )
                if n:
                    emitted.append(n)
            self._prev_running_apps = current_running

        # 5. Long-running dev commands
        threshold = max(30, int(prefs.get("long_process_threshold_s", 120)))
        for r in db.query("SELECT command_id, command_display, created_at FROM command_history WHERE status='running'"):
            cid = str(r["command_id"])
            if cid in self._seen_long_cmds:
                continue
            try:
                from datetime import datetime

                age = (datetime.now().astimezone() - datetime.fromisoformat(r["created_at"])).total_seconds()
                if age >= threshold:
                    self._seen_long_cmds.add(cid)
                    n = notification_manager.emit(
                        source="long_running_process",
                        category="developer",
                        priority="normal",
                        title=f"Long-Running Command ({int(age)}s)",
                        message=str(r["command_display"])[:200],
                        payload={"command_id": cid, "elapsed_s": int(age)},
                    )
                    if n:
                        emitted.append(n)
            except Exception:
                continue

        # 6. Explicitly watched approved folders
        for fstr in (prefs.get("watched_folders") or [])[:10]:
            try:
                p = Path(fstr)
                if not p.exists() or not p.is_dir():
                    continue
                entries = list(p.iterdir())
                fp = (len(entries), max((e.stat().st_mtime for e in entries), default=0.0))
                prev_fp = self._folder_fingerprints.get(fstr)
                self._folder_fingerprints[fstr] = fp
                if prev_fp is not None and fp != prev_fp:
                    n = notification_manager.emit(
                        source="folder_change",
                        category="files",
                        priority="low",
                        title=f"Folder Changed: {p.name}",
                        message=f"Detected change in '{fstr}' ({prev_fp[0]} -> {fp[0]} item(s)).",
                        payload={"folder": fstr, "prev_count": prev_fp[0], "new_count": fp[0]},
                    )
                    if n:
                        emitted.append(n)
            except Exception:
                continue

        return emitted


proactive_monitor = ProactiveMonitor()
