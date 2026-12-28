"""Concurrent stdout/stderr reader with ANSI stripping, secret redaction & WebSocket streaming."""
from __future__ import annotations

import re
import threading
from typing import Callable

from workspace.permission_manager import redact_secrets

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
MAX_OUTPUT_CHARS = 256_000


def clean_output(text: str) -> str:
    return redact_secrets(_ANSI_RE.sub("", text or ""))


class OutputCollector:
    def __init__(
        self,
        command_id: str,
        on_chunk: Callable[[str, str, str], None] | None = None,
    ) -> None:
        self.command_id = command_id
        self.on_chunk = on_chunk
        self._lock = threading.Lock()
        self._stdout: list[str] = []
        self._stderr: list[str] = []
        self._stdout_len = 0
        self._stderr_len = 0

    def _append(self, stream_name: str, chunk: str) -> None:
        cleaned = clean_output(chunk)
        if not cleaned:
            return
        with self._lock:
            if stream_name == "stdout":
                if self._stdout_len < MAX_OUTPUT_CHARS:
                    piece = cleaned[: MAX_OUTPUT_CHARS - self._stdout_len]
                    self._stdout.append(piece)
                    self._stdout_len += len(piece)
            else:
                if self._stderr_len < MAX_OUTPUT_CHARS:
                    piece = cleaned[: MAX_OUTPUT_CHARS - self._stderr_len]
                    self._stderr.append(piece)
                    self._stderr_len += len(piece)
        if self.on_chunk:
            try:
                self.on_chunk(self.command_id, stream_name, cleaned[:2000])
            except Exception:
                pass

    def read_stream(self, pipe, stream_name: str) -> None:
        try:
            for line in iter(pipe.readline, ""):
                if not line:
                    break
                self._append(stream_name, line)
        except Exception:
            pass
        finally:
            try:
                pipe.close()
            except Exception:
                pass

    def start_threads(self, proc) -> list[threading.Thread]:
        t_out = threading.Thread(target=self.read_stream, args=(proc.stdout, "stdout"), daemon=True)
        t_err = threading.Thread(target=self.read_stream, args=(proc.stderr, "stderr"), daemon=True)
        t_out.start()
        t_err.start()
        return [t_out, t_err]

    def stdout_text(self) -> str:
        with self._lock:
            return "".join(self._stdout)

    def stderr_text(self) -> str:
        with self._lock:
            return "".join(self._stderr)
