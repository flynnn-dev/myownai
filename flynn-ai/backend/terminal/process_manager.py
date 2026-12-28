"""Restricted subprocess runner with timeouts & Windows process-tree cancellation."""
from __future__ import annotations

import os
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from terminal.output_reader import OutputCollector

_SAFE_ENV_KEYS = (
    "PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP",
    "USERPROFILE", "APPDATA", "LOCALAPPDATA", "HOMEDRIVE", "HOMEPATH",
    "PATHEXT", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA",
    "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS",
    "NODE_ENV", "PYTHONIOENCODING", "PYTHONUTF8",
)


def restricted_env() -> dict[str, str]:
    """Build a minimal environment omitting FLYNN/OpenAI/search API secrets."""
    env = {k: os.environ[k] for k in _SAFE_ENV_KEYS if k in os.environ}
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")
    env["NO_COLOR"] = "1"
    return env


def kill_process_tree(proc: subprocess.Popen) -> None:
    """Terminate a process and all its Windows child processes cleanly."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                timeout=5,
                shell=False,
            )
        except Exception:
            pass
    try:
        proc.kill()
    except Exception:
        pass


@dataclass
class ProcessResult:
    status: str  # completed | failed | timeout | cancelled
    exit_code: int | None
    stdout: str
    stderr: str
    duration_ms: int


class ProcessManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active: dict[str, tuple[subprocess.Popen, threading.Event]] = {}

    def running_count(self) -> int:
        with self._lock:
            return len(self._active)

    def cancel(self, command_id: str) -> bool:
        with self._lock:
            entry = self._active.get(command_id)
        if not entry:
            return False
        proc, cancel_ev = entry
        cancel_ev.set()
        kill_process_tree(proc)
        return True

    def cancel_all(self, _reason: str = "stop") -> int:
        with self._lock:
            items = list(self._active.items())
        for _cid, (proc, cancel_ev) in items:
            cancel_ev.set()
            kill_process_tree(proc)
        return len(items)

    def run_process(
        self,
        command_id: str,
        resolved_argv: tuple[str, ...],
        cwd: Path,
        *,
        timeout_s: float = 180.0,
        on_chunk: Callable[[str, str, str], None] | None = None,
    ) -> ProcessResult:
        started = time.perf_counter()
        cancel_ev = threading.Event()
        collector = OutputCollector(command_id, on_chunk=on_chunk)

        proc = subprocess.Popen(
            list(resolved_argv),
            cwd=str(cwd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=restricted_env(),
            shell=False,
        )
        with self._lock:
            self._active[command_id] = (proc, cancel_ev)

        readers = collector.start_threads(proc)
        timed_out = False
        try:
            deadline = started + max(1.0, float(timeout_s))
            while proc.poll() is None:
                if cancel_ev.is_set():
                    kill_process_tree(proc)
                    break
                if time.perf_counter() >= deadline:
                    timed_out = True
                    kill_process_tree(proc)
                    break
                time.sleep(0.05)
            try:
                proc.wait(timeout=3.0)
            except Exception:
                pass
            for t in readers:
                t.join(timeout=2.0)
        finally:
            with self._lock:
                self._active.pop(command_id, None)

        duration_ms = int((time.perf_counter() - started) * 1000)
        rc = proc.returncode
        if cancel_ev.is_set():
            status = "cancelled"
        elif timed_out:
            status = "timeout"
        elif rc == 0:
            status = "completed"
        else:
            status = "failed"

        return ProcessResult(
            status=status,
            exit_code=rc,
            stdout=collector.stdout_text(),
            stderr=collector.stderr_text(),
            duration_ms=duration_ms,
        )


process_manager = ProcessManager()
