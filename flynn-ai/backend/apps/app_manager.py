"""Windows application discovery, process monitor, safe launcher, closer & profiles."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import psutil

from computer import screenshot, windows
from computer.applications import ALLOWED_APPS, AppSpec
from database import db
from files.workspace_guard import resolve_approved_path
from memory import personal_memory

SYSTEM_CRITICAL_PROCESSES = frozenset({
    "system",
    "system idle process",
    "registry",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "winlogon.exe",
    "services.exe",
    "lsass.exe",
    "svchost.exe",
    "dwm.exe",
    "explorer.exe",
    "msmpeng.exe",
    "securityhealthservice.exe",
    "audiodg.exe",
    "taskmgr.exe",
    "conhost.exe",
    "fontdrvhost.exe",
    "ntoskrnl.exe",
    "spoolsv.exe",
    "sihost.exe",
    "ctfmon.exe",
})

_LOCAL = Path(os.environ.get("LOCALAPPDATA", ""))
_PF = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
_PF86 = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))

PRODUCTIVITY_APPS: dict[str, AppSpec] = {
    **ALLOWED_APPS,
    "vscode": AppSpec(
        "vscode",
        "VS Code",
        (
            _LOCAL / "Programs" / "Microsoft VS Code" / "Code.exe",
            _PF / "Microsoft VS Code" / "Code.exe",
        ),
        "code",
        frozenset({"Chrome_WidgetWin_1"}),
        ("visual studio code", "cursor"),
        ("vs code", "code", "editor", "visual studio code"),
    ),
    "terminal": AppSpec(
        "terminal",
        "Windows Terminal",
        (_LOCAL / "Microsoft" / "WindowsApps" / "wt.exe",),
        "wt.exe",
        frozenset({"CASCADIA_HOSTING_WINDOW_CLASS"}),
        ("windows terminal", "powershell"),
        ("windows terminal", "wt", "powershell terminal"),
    ),
    "edge": AppSpec(
        "edge",
        "Microsoft Edge",
        (_PF86 / "Microsoft" / "Edge" / "Application" / "msedge.exe", _PF / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
        "msedge.exe",
        frozenset(),
        ("microsoft edge",),
        ("microsoft edge", "msedge"),
        ("--new-window",),
    ),
}


def resolve_productivity_app(name: str) -> str:
    n = (name or "").strip().lower().removesuffix(".exe")
    if n in PRODUCTIVITY_APPS:
        return n
    for key, spec in PRODUCTIVITY_APPS.items():
        if n == spec.label.lower() or n in spec.aliases:
            return key
    raise ValueError(
        f"'{name}' is not in the approved application allowlist. Allowed: {', '.join(PRODUCTIVITY_APPS)}."
    )


def list_running_processes(*, sort_by: str = "ram", limit: int = 40) -> dict[str, Any]:
    procs: list[dict[str, Any]] = []
    crashed_or_zombie: list[dict[str, Any]] = []
    for p in psutil.process_iter(["pid", "name", "memory_info", "cpu_percent", "status"]):
        try:
            info = p.info
            name = str(info.get("name") or "")
            if not name:
                continue
            mem = info.get("memory_info")
            ram_mb = round((mem.rss / (1024 * 1024)) if mem else 0.0, 1)
            cpu = round(float(info.get("cpu_percent") or 0.0), 1)
            st = str(info.get("status") or "running")
            is_crit = name.lower() in SYSTEM_CRITICAL_PROCESSES
            rec = {
                "pid": int(info["pid"]),
                "name": name,
                "ram_mb": ram_mb,
                "cpu_percent": cpu,
                "status": st,
                "critical": is_crit,
            }
            procs.append(rec)
            if st in ("zombie", "dead"):
                crashed_or_zombie.append(rec)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    key_fn = (lambda r: r["cpu_percent"]) if sort_by == "cpu" else (lambda r: r["ram_mb"])
    procs.sort(key=key_fn, reverse=True)
    return {
        "total_processes": len(procs),
        "sort_by": sort_by,
        "processes": procs[:max(1, min(limit, 150))],
        "crashed_or_zombie": crashed_or_zombie,
    }


def _registry_installed_summary(limit: int = 60) -> list[dict[str, str]]:
    found: dict[str, dict[str, str]] = {}
    if os.name != "nt":
        return []
    try:
        import winreg

        roots = (
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        )
        for hive, subkey in roots:
            try:
                with winreg.OpenKey(hive, subkey) as key:
                    for i in range(winreg.QueryInfoKey(key)[0]):
                        try:
                            sname = winreg.EnumKey(key, i)
                            with winreg.OpenKey(key, sname) as sk:
                                disp = str(winreg.QueryValueEx(sk, "DisplayName")[0]).strip()
                                if not disp or disp.lower() in found:
                                    continue
                                try:
                                    ver = str(winreg.QueryValueEx(sk, "DisplayVersion")[0]).strip()
                                except OSError:
                                    ver = ""
                                found[disp.lower()] = {"name": disp, "version": ver}
                        except OSError:
                            continue
            except OSError:
                continue
    except Exception:
        return []
    return sorted(found.values(), key=lambda x: x["name"].lower())[:limit]


def list_installed_apps() -> dict[str, Any]:
    approved = []
    for k, spec in PRODUCTIVITY_APPS.items():
        exe = spec.resolve()
        approved.append({
            "key": k,
            "label": spec.label,
            "installed": exe is not None,
            "path": str(exe) if exe else None,
        })
    return {"approved_apps": approved, "system_apps": _registry_installed_summary(60)}


def launch_app(name: str, *, target_path: str | None = None) -> dict[str, Any]:
    key = resolve_productivity_app(name)
    spec = PRODUCTIVITY_APPS[key]
    exe = spec.resolve()
    if exe is None:
        raise FileNotFoundError(f"{spec.label} is not installed on this computer.")

    argv = [str(exe), *spec.args]
    if target_path and target_path.strip():
        tp = resolve_approved_path(target_path.strip(), allow_missing=False)
        argv.append(str(tp))

    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    proc = subprocess.Popen(
        argv,
        shell=False,
        close_fds=True,
        creationflags=flags,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    db.audit("automation_app_launched", app=key, pid=proc.pid, target=target_path)
    return {"launched": True, "app": key, "label": spec.label, "pid": proc.pid, "path": str(exe)}


def close_app(
    *,
    pid: int | None = None,
    name: str | None = None,
    force: bool = False,
    approved: bool = False,
) -> dict[str, Any]:
    if not approved:
        raise PermissionError("Closing or force-closing applications requires explicit approval (approved=true).")
    if pid is None and not (name and name.strip()):
        raise ValueError("Provide either 'pid' or 'name'.")

    targets: list[psutil.Process] = []
    if pid is not None:
        try:
            targets = [psutil.Process(int(pid))]
        except psutil.NoSuchProcess as exc:
            raise FileNotFoundError(f"Process PID {pid} is not running.") from exc
    else:
        want = name.strip().lower()
        want_exe = want if want.endswith(".exe") else f"{want}.exe"
        for p in psutil.process_iter(["pid", "name"]):
            try:
                pn = str(p.info.get("name") or "").lower()
                if pn in (want, want_exe):
                    targets.append(p)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

    if not targets:
        raise FileNotFoundError(f"No matching running process found for '{name or pid}'.")

    closed: list[dict[str, Any]] = []
    for p in targets:
        pname = ""
        try:
            pname = p.name()
        except Exception:
            pass
        if pname.lower() in SYSTEM_CRITICAL_PROCESSES or p.pid in (0, 4):
            raise PermissionError(f"Refusing to close system-critical process '{pname}' (PID {p.pid}).")
        if force:
            p.kill()
        else:
            p.terminate()
        try:
            p.wait(timeout=3.0)
        except psutil.TimeoutExpired:
            if not force:
                closed.append({"pid": p.pid, "name": pname, "status": "terminate_sent"})
                continue
        closed.append({"pid": p.pid, "name": pname, "status": "killed" if force else "terminated"})

    db.audit("automation_app_closed", targets=closed, force=force)
    return {"closed": closed, "force": force}


def focus_window(query: str) -> dict[str, Any]:
    q = (query or "").strip().lower()
    if not q:
        raise ValueError("Window query is required.")
    for w in windows.list_windows():
        if q in w.title.lower() or q in w.class_name.lower():
            ok = windows.focus_window(w.hwnd)
            return {"focused": ok, "window": w.to_dict()}
    raise FileNotFoundError(f"No visible window matching '{query}'.")


def capture_app_screenshot(query: str | None = None) -> dict[str, Any]:
    if query:
        focus_window(query)
        time.sleep(0.25)
    return screenshot.capture(1280, 75)


def is_app_running(name: str) -> bool:
    low = (name or "").strip().lower()
    want_exe = low if low.endswith(".exe") else f"{low}.exe"
    for p in psutil.process_iter(["name"]):
        try:
            pn = str(p.info.get("name") or "").lower()
            if pn in (low, want_exe):
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return False


# ------------------------------------------------------------ App Profiles
def list_profiles() -> list[dict[str, Any]]:
    items = personal_memory.list_items(category="frequent_app", limit=50)
    out = []
    for it in items:
        meta = it.get("metadata") or {}
        if isinstance(meta.get("apps"), list):
            out.append({
                "id": it["id"],
                "name": it["title"],
                "key": it["key"],
                "description": it["content"],
                "apps": meta["apps"],
            })
    return out


def save_profile(name: str, apps: list[dict[str, str]], description: str = "") -> dict[str, Any]:
    clean_name = name.strip()
    if not clean_name or not apps:
        raise ValueError("Profile name and at least one app entry are required.")
    validated_apps = []
    for entry in apps:
        app_key = resolve_productivity_app(str(entry.get("app") or ""))
        tp = str(entry.get("target_path") or "").strip() or None
        if tp:
            resolve_approved_path(tp, allow_missing=False)
        validated_apps.append({"app": app_key, "target_path": tp})
    return personal_memory.create_item(
        category="frequent_app",
        key=clean_name.lower().replace(" ", "_"),
        title=clean_name,
        content=description or f"Launches {', '.join(a['app'] for a in validated_apps)}",
        metadata={"apps": validated_apps},
        source="user",
        approved=True,
    )


def launch_profile(name: str) -> dict[str, Any]:
    low = name.strip().lower()
    prof = next((p for p in list_profiles() if p["name"].lower() == low or p["key"].lower() == low), None)
    if not prof:
        raise KeyError(f"Application profile '{name}' not found.")
    results = []
    for entry in prof["apps"]:
        results.append(launch_app(entry["app"], target_path=entry.get("target_path")))
    return {"profile": prof["name"], "launched": results}
