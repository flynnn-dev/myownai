"""Hardware profile detection, concurrency semaphores, and periodic resource cleanup."""
from __future__ import annotations

import asyncio
import logging
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psutil

from computer.system_monitor import monitor
from config import config
from database import db

log = logging.getLogger("flynn.resources")


def detect_hardware_profile() -> dict[str, Any]:
    snap = monitor.snapshot()
    vm = psutil.virtual_memory()
    return {
        "cpu_physical_cores": psutil.cpu_count(logical=False),
        "cpu_logical_cores": psutil.cpu_count(logical=True),
        "cpu_percent": snap.get("cpu", {}).get("percent", 0.0),
        "ram_total_gb": round(vm.total / (1024 ** 3), 2),
        "ram_used_gb": round((vm.total - vm.available) / (1024 ** 3), 2),
        "ram_percent": round(vm.percent, 1),
        "gpu": snap.get("gpu"),
        "ffmpeg_available": bool(shutil.which("ffmpeg")),
        "ffprobe_available": bool(shutil.which("ffprobe")),
        "tesseract_available": bool(shutil.which("tesseract")),
        "nvidia_smi_available": bool(shutil.which("nvidia-smi")),
        "max_concurrent_multimodal": config.max_concurrent_multimodal,
        "multimodal_max_mb": config.multimodal_max_mb,
    }


class ResourceCleaner:
    def __init__(self, interval_s: float | None = None) -> None:
        self.interval_s = max(30.0, float(interval_s or config.resource_cleanup_interval))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.multimodal_semaphore = asyncio.Semaphore(max(1, config.max_concurrent_multimodal))
        self.last_cleanup: dict[str, Any] | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="flynn-resource-cleanup", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval_s):
            try:
                self.cleanup_all()
            except Exception as exc:
                log.debug("Resource cleanup error: %s", exc)

    def cleanup_all(self) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        removed_assets = 0
        freed_bytes = 0
        try:
            expired = db.query(
                "SELECT id, disk_path, size_bytes FROM multimodal_assets WHERE expires_at <= ?",
                (now_iso,),
            )
            for row in expired:
                p = Path(row["disk_path"])
                if p.exists() and p.is_file():
                    try:
                        freed_bytes += p.stat().st_size
                        p.unlink()
                    except OSError:
                        pass
                db.execute("DELETE FROM multimodal_assets WHERE id=?", (row["id"],))
                removed_assets += 1
        except Exception as exc:
            log.debug("Asset cleanup warning: %s", exc)

        # Clean stray temp dirs under multimodal_dir/tmp
        tmp_dir = config.multimodal_dir / "tmp"
        removed_tmp = 0
        if tmp_dir.exists():
            cutoff = time.time() - 600
            for child in list(tmp_dir.iterdir()):
                try:
                    if child.stat().st_mtime < cutoff:
                        if child.is_dir():
                            shutil.rmtree(child, ignore_errors=True)
                        else:
                            freed_bytes += child.stat().st_size
                            child.unlink(missing_ok=True)
                        removed_tmp += 1
                except OSError:
                    pass

        cur_ctx = db.execute("DELETE FROM context_snapshots WHERE expires_at <= ?", (now_iso,))
        cur_mem = db.execute("DELETE FROM memory_entries WHERE expires_at IS NOT NULL AND expires_at <= ?", (now_iso,))

        # Evict stale cached screen capture if sharing is off
        cleared_screen = False
        try:
            from screen.capture_manager import screen_capture_manager

            if not screen_capture_manager.sharing_active and screen_capture_manager.has_cached_image():
                screen_capture_manager.clear_cache()
                cleared_screen = True
        except Exception:
            pass

        result = {
            "timestamp": now_iso,
            "removed_assets": removed_assets,
            "removed_temp_items": removed_tmp,
            "removed_context_snapshots": int(cur_ctx.rowcount or 0),
            "removed_expired_memories": int(cur_mem.rowcount or 0),
            "cleared_screen_cache": cleared_screen,
            "freed_kb": round(freed_bytes / 1024.0, 2),
        }
        self.last_cleanup = result
        return result


resource_cleaner = ResourceCleaner()
