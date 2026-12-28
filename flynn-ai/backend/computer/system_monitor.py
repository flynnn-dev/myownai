"""Background CPU / RAM / disk sampler."""
from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
from collections import deque

import psutil

_START = time.time()


class SystemMonitor:
    def __init__(self, interval: float = 1.0, history: int = 60):
        self.interval = interval
        self._cpu_hist: deque[float] = deque(maxlen=history)
        self._ram_hist: deque[float] = deque(maxlen=history)
        self._gpu_hist: deque[float] = deque(maxlen=history)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._process = psutil.Process(os.getpid())
        self._latest: dict = {}
        self._nvidia_smi = shutil.which("nvidia-smi")
        self._last_gpu_sample_at: float = 0.0
        self._last_gpu: dict | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        psutil.cpu_percent(interval=None)  # prime
        self._process.cpu_percent(interval=None)
        self._sample()
        self._thread = threading.Thread(target=self._loop, name="flynn-sysmon", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                self._sample()
            except Exception:
                pass

    def _sample_gpu(self) -> dict | None:
        if not self._nvidia_smi:
            return None
        now = time.monotonic()
        if self._last_gpu_sample_at and (now - self._last_gpu_sample_at) < 5.0:
            return self._last_gpu
        self._last_gpu_sample_at = now
        try:
            proc = subprocess.run(
                [
                    self._nvidia_smi,
                    "--query-gpu=name,memory.total,memory.used,utilization.gpu,temperature.gpu",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=2.5,
            )
            if proc.returncode != 0 or not proc.stdout.strip():
                return self._last_gpu
            line = proc.stdout.strip().splitlines()[0]
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 5:
                return self._last_gpu
            self._last_gpu = {
                "name": parts[0],
                "vram_total_mb": int(float(parts[1])),
                "vram_used_mb": int(float(parts[2])),
                "utilization_percent": round(float(parts[3]), 1),
                "temperature_c": round(float(parts[4]), 1),
            }
        except Exception:
            pass
        return self._last_gpu

    def _sample(self) -> None:
        cpu = psutil.cpu_percent(interval=None)
        vm = psutil.virtual_memory()
        gpu = self._sample_gpu()
        try:
            disk = psutil.disk_usage(os.path.splitdrive(os.getcwd())[0] + "\\")
            disk_info = {"percent": disk.percent, "used_gb": round(disk.used / 1e9, 1),
                         "total_gb": round(disk.total / 1e9, 1)}
        except Exception:
            disk_info = None
        with self._process.oneshot():
            proc = {"cpu_percent": round(self._process.cpu_percent(interval=None) / psutil.cpu_count(), 1),
                    "memory_mb": round(self._process.memory_info().rss / 1e6, 1)}
        with self._lock:
            self._cpu_hist.append(round(cpu, 1))
            self._ram_hist.append(round(vm.percent, 1))
            if gpu is not None:
                self._gpu_hist.append(float(gpu["utilization_percent"]))
            self._latest = {
                "cpu": {"percent": round(cpu, 1), "cores": psutil.cpu_count(logical=True),
                        "physical_cores": psutil.cpu_count(logical=False)},
                "ram": {"percent": round(vm.percent, 1), "used_gb": round((vm.total - vm.available) / 1e9, 2),
                        "total_gb": round(vm.total / 1e9, 2)},
                "gpu": gpu,
                "disk": disk_info,
                "process": proc,
                "sampled_at": time.time(),
            }

    def snapshot(self) -> dict:
        with self._lock:
            data = dict(self._latest)
            data["history"] = {
                "cpu": list(self._cpu_hist),
                "ram": list(self._ram_hist),
                "gpu": list(self._gpu_hist),
            }
        data["uptime_s"] = round(time.time() - _START, 1)
        return data


monitor = SystemMonitor()
