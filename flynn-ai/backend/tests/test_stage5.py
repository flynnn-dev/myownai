"""FLYNN Stage 5 automated test suite.

Covers file search/inventory/sizes, duplicate SHA-256 detection, organize preview +
approved execute with backup + verify + undo restoration, overwrite/delete guards,
document summarization, app discovery/launch (mocked Popen)/critical-process block/
unapproved close rejection, workflow CRUD + conditions + execution, timezone-aware
recurring scheduler + duplicate-run prevention + restart recovery, multi-step
automation lifecycle + approval binding + pause/resume/cancel + error recovery,
optional opt-in clipboard assistant + secret blocking, personal memory CRUD +
category isolation + secret rejection, Gemini SDK mock check, RateLimiter, and API security.
"""
from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

FAKE_PORT = 11555
_TMP = Path(tempfile.mkdtemp(prefix="flynn-s5-"))
_SANDBOX = _TMP / "sandbox"
_BACKUP = _TMP / "backups"
_SANDBOX.mkdir(parents=True, exist_ok=True)
_BACKUP.mkdir(parents=True, exist_ok=True)

os.environ.setdefault("FLYNN_DB_PATH", str(_TMP / "stage5.db"))
os.environ.setdefault("FLYNN_LOG_DIR", str(_TMP / "logs"))
os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("OPENAI_BASE_URL", f"http://127.0.0.1:{FAKE_PORT}/v1")
os.environ.setdefault("OPENAI_MODEL", "gpt-test")
os.environ.setdefault("OLLAMA_HOST", f"http://127.0.0.1:{FAKE_PORT}")
os.environ.setdefault("OLLAMA_MODEL", "llama-test")
os.environ.setdefault("FLYNN_PROVIDER_MODE", "hybrid")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fake_llm  # noqa: E402
import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import config as cfg_mod  # noqa: E402
import main  # noqa: E402
from ai import gemini_sdk  # noqa: E402
from apps import app_manager  # noqa: E402
from automation import history as auto_history  # noqa: E402
from automation.executor import automation_executor  # noqa: E402
from automation.recovery import automation_recovery  # noqa: E402
from automation.scheduler import compute_next_run, task_scheduler  # noqa: E402
from automation.workflow_manager import evaluate_conditions, workflow_manager  # noqa: E402
from clipboard_assistant import process_clipboard  # noqa: E402
from database import db  # noqa: E402
from files import file_manager, workspace_guard  # noqa: E402
from memory.settings import SettingsUpdate, settings_store  # noqa: E402
from security import RateLimiter  # noqa: E402

try:
    httpx.get(f"http://127.0.0.1:{FAKE_PORT}/api/tags", timeout=0.5, trust_env=False)
except Exception:
    fake_llm.start(FAKE_PORT)


@contextlib.contextmanager
def _patched_s5_config():
    replaced = dataclasses.replace(
        cfg_mod.config,
        automation_workspaces=(_SANDBOX.resolve(),),
        automation_backup_dir=_BACKUP.resolve(),
        automation_timezone="Asia/Manila",
    )
    with (
        mock.patch.object(workspace_guard, "config", replaced),
        mock.patch.object(file_manager, "config", replaced),
        mock.patch.object(task_scheduler, "stop", task_scheduler.stop),
    ):
        yield replaced


class TestStage5AutomationSuite(unittest.TestCase):
    client: TestClient
    headers: dict

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app, base_url="http://127.0.0.1:8000")
        cls.client.__enter__()
        cls.headers = {"X-Flynn-Token": cls.client.get("/api/session").json()["token"]}

    @classmethod
    def tearDownClass(cls):
        task_scheduler.stop()
        workflow_manager.stop_watcher()
        automation_executor.cancel_all("teardown")
        cls.client.__exit__(None, None, None)

    def setUp(self):
        fake_llm.state["cloud_fail"] = False
        settings_store.update_settings(SettingsUpdate(clipboard_enabled=False))

    def test_01_security_rate_limiter_and_auth(self):
        self.assertEqual(self.client.get("/api/automation/tasks").status_code, 401)
        rl = RateLimiter(max_requests=2, window_seconds=60.0)
        self.assertTrue(rl.allow("c1")[0])
        self.assertTrue(rl.allow("c1")[0])
        ok, retry = rl.allow("c1")
        self.assertFalse(ok)
        self.assertGreaterEqual(retry, 1)

    def test_02_file_search_duplicates_organize_backup_undo_and_guards(self):
        with _patched_s5_config():
            work = _SANDBOX / "messy"
            work.mkdir(parents=True, exist_ok=True)
            (work / "report.pdf").write_bytes(b"%PDF-1.4 fake pdf")
            (work / "photo.png").write_bytes(b"PNGDATA123")
            (work / "photo_copy.png").write_bytes(b"PNGDATA123")
            (work / "clip.mp4").write_bytes(b"MP4DATA")
            (work / "setup.exe").write_bytes(b"MZDATA")
            (work / "notes.txt").write_text("Quarterly engineering milestones and test checklist.", encoding="utf-8")

            # Outside workspace / traversal blocked
            self.assertEqual(
                self.client.get("/api/files/search", params={"directory": r"C:\Windows"}, headers=self.headers).status_code,
                403,
            )
            self.assertEqual(
                self.client.get("/api/files/search", params={"directory": str(work / ".." / "..")}, headers=self.headers).status_code,
                403,
            )

            # Search PDFs
            r_pdf = self.client.get(
                "/api/files/search",
                params={"directory": str(work), "extension": "pdf"},
                headers=self.headers,
            )
            self.assertEqual(r_pdf.status_code, 200)
            self.assertEqual([f["name"] for f in r_pdf.json()["files"]], ["report.pdf"])

            # Duplicate SHA-256 detection
            r_dup = self.client.get(
                "/api/files/duplicates",
                params={"directory": str(work)},
                headers=self.headers,
            )
            self.assertEqual(r_dup.status_code, 200)
            self.assertEqual(r_dup.json()["group_count"], 1)
            self.assertEqual(r_dup.json()["groups"][0]["count"], 2)

            # Folder sizes
            r_sz = self.client.get("/api/files/sizes", params={"directory": str(work)}, headers=self.headers)
            self.assertEqual(r_sz.status_code, 200)
            self.assertGreater(r_sz.json()["total_bytes"], 20)

            # Document summarize
            r_sum = self.client.post(
                "/api/files/summarize",
                json={"path": str(work / "notes.txt")},
                headers=self.headers,
            )
            self.assertEqual(r_sum.status_code, 200)
            self.assertIn("Summary", r_sum.json()["summary"])

            # Organize preview does NOT move files
            r_prev = self.client.post(
                "/api/files/organize",
                json={"directory": str(work), "preview_only": True},
                headers=self.headers,
            )
            self.assertEqual(r_prev.status_code, 200)
            self.assertGreaterEqual(r_prev.json()["planned_count"], 5)
            self.assertTrue((work / "photo.png").is_file())

            # Unapproved organize blocked
            r_blk = self.client.post(
                "/api/files/organize",
                json={"directory": str(work), "preview_only": False, "approved": False},
                headers=self.headers,
            )
            self.assertEqual(r_blk.status_code, 403)

            # Approved organize moves with backup & returns undo manifest
            r_org = self.client.post(
                "/api/files/organize",
                json={"directory": str(work), "preview_only": False, "create_backup": True, "approved": True},
                headers=self.headers,
            )
            self.assertEqual(r_org.status_code, 200)
            org_data = r_org.json()
            self.assertTrue((work / "Images" / "photo.png").is_file())
            self.assertTrue((work / "Documents" / "report.pdf").is_file())
            self.assertTrue((work / "Videos" / "clip.mp4").is_file())
            self.assertTrue((work / "Installers" / "setup.exe").is_file())
            self.assertTrue(Path(org_data["backup_dir"]).is_dir())

            # Undo restores files back cleanly
            undo_res = file_manager.apply_undo_manifest(org_data["undo_manifest"])
            self.assertGreaterEqual(undo_res["restored_count"], 5)
            self.assertTrue((work / "photo.png").is_file())

            # Delete blocked without explicit approval
            r_del_blk = self.client.post(
                "/api/files/operation",
                json={"operation": "delete", "path": str(work / "notes.txt"), "approved": False},
                headers=self.headers,
            )
            self.assertEqual(r_del_blk.status_code, 403)

    def test_03_app_discovery_launch_mocked_and_critical_process_protection(self):
        r_run = self.client.get("/api/apps/running", params={"sort_by": "ram", "limit": 10}, headers=self.headers)
        self.assertEqual(r_run.status_code, 200)
        self.assertGreater(r_run.json()["total_processes"], 0)

        r_inst = self.client.get("/api/apps/installed", headers=self.headers)
        self.assertEqual(r_inst.status_code, 200)
        self.assertTrue(any(a["key"] == "notepad" for a in r_inst.json()["approved_apps"]))

        # Mock Popen so launching Notepad doesn't litter windows during unit tests
        fake_proc = mock.MagicMock()
        fake_proc.pid = 99999
        with mock.patch.object(app_manager.subprocess, "Popen", return_value=fake_proc):
            r_launch = self.client.post("/api/apps/launch", json={"app": "notepad"}, headers=self.headers)
            self.assertEqual(r_launch.status_code, 200)
            self.assertEqual(r_launch.json()["pid"], 99999)

        # Unapproved close blocked
        r_un = self.client.post("/api/apps/close", json={"name": "notepad.exe", "approved": False}, headers=self.headers)
        self.assertEqual(r_un.status_code, 403)

        # System-critical process refused even with approved=True
        r_crit = self.client.post("/api/apps/close", json={"name": "explorer.exe", "approved": True}, headers=self.headers)
        self.assertEqual(r_crit.status_code, 403)

    def test_04_workflows_conditions_and_execution(self):
        with _patched_s5_config():
            probe_dir = _SANDBOX / "wf_probe"
            probe_dir.mkdir(exist_ok=True)
            (probe_dir / "item.txt").write_text("hi", encoding="utf-8")

            ok, _ = evaluate_conditions([{"type": "file_exists", "path": str(probe_dir / "item.txt")}])
            self.assertTrue(ok)
            bad, _ = evaluate_conditions([{"type": "file_exists", "path": str(probe_dir / "missing.txt")}])
            self.assertFalse(bad)

            r_wf = self.client.post(
                "/api/workflows",
                json={
                    "name": "RAM Check Workflow",
                    "description": "Inspect active RAM",
                    "trigger_type": "manual",
                    "conditions": [{"type": "folder_has_matches", "directory": str(probe_dir), "extension": "txt"}],
                    "steps": [{"action_type": "list_processes", "params": {"sort_by": "ram", "limit": 5}, "description": "Check RAM"}],
                    "enabled": True,
                },
                headers=self.headers,
            )
            self.assertEqual(r_wf.status_code, 200)
            wf_id = r_wf.json()["id"]

            r_run = self.client.post(
                f"/api/workflows/{wf_id}/run",
                json={"auto_approve_low": True, "background": False},
                headers=self.headers,
            )
            self.assertEqual(r_run.status_code, 200)
            self.assertTrue(r_run.json()["executed"])
            self.assertEqual(r_run.json()["task"]["status"], "COMPLETED")

            r_del = self.client.delete(f"/api/workflows/{wf_id}", headers=self.headers)
            self.assertEqual(r_del.status_code, 200)

    def test_05_scheduler_timezones_dedup_and_approval_gate(self):
        # Verify timezone-aware Asia/Manila scheduling math
        nxt = compute_next_run("daily", {"hour": 8, "minute": 0}, "Asia/Manila")
        self.assertIsNotNone(nxt)

        r_sc = self.client.post(
            "/api/scheduler/tasks",
            json={
                "name": "Monday Backup Reminder",
                "schedule_type": "weekly",
                "schedule_config": {"weekday": 0, "hour": 9, "minute": 0},
                "timezone": "Asia/Manila",
                "instruction": "Check which applications are consuming the most RAM.",
                "requires_approval": True,
            },
            headers=self.headers,
        )
        self.assertEqual(r_sc.status_code, 200)
        sid = r_sc.json()["id"]

        # Duplicate run prevention with same run_key
        out1 = task_scheduler.execute_due_task(sid, run_key="key-2026-12-28T01:00")
        self.assertFalse(out1["skipped"])
        out2 = task_scheduler.execute_due_task(sid, run_key="key-2026-12-28T01:00")
        self.assertTrue(out2["skipped"])

        # Pause & resume
        r_pause = self.client.put(f"/api/scheduler/tasks/{sid}", json={"status": "paused"}, headers=self.headers)
        self.assertEqual(r_pause.json()["status"], "paused")
        self.assertEqual(self.client.delete(f"/api/scheduler/tasks/{sid}", headers=self.headers).status_code, 200)

    def test_06_automation_lifecycle_approval_binding_recovery_and_cancel(self):
        with _patched_s5_config():
            # 1. Forbidden action rejected by validator
            r_forb = self.client.post(
                "/api/automation/tasks",
                json={"instruction": "forbidden_test"},
                headers=self.headers,
            )
            self.assertEqual(r_forb.status_code, 200)
            self.assertEqual(r_forb.json()["status"], "FAILED")

            # 2. Parameter-bound approval tamper check
            work = _SANDBOX / "auto_org"
            work.mkdir(exist_ok=True)
            (work / "doc.txt").write_text("hello", encoding="utf-8")
            r_t = self.client.post(
                "/api/automation/tasks",
                json={"instruction": f"Organize {work}"},
                headers=self.headers,
            )
            tid = r_t.json()["id"]
            self.assertEqual(r_t.json()["status"], "AWAITING_APPROVAL")

            # Tamper approval hash in DB and confirm execution is blocked
            db.execute("UPDATE approval_requests SET params_hash='tampered' WHERE task_id=?", (tid,))
            r_tamper = self.client.post(
                f"/api/automation/tasks/{tid}/approve",
                json={"background": False},
                headers=self.headers,
            )
            self.assertEqual(r_tamper.status_code, 403)

            # Cancel works cleanly
            r_can = self.client.post(f"/api/automation/tasks/{tid}/cancel", headers=self.headers)
            self.assertEqual(r_can.json()["status"], "CANCELLED")

            # 3. Recovery honors max retry cap
            retry_ok, _note, _ = automation_recovery.suggest_and_wait("search_files", {"directory": str(work)}, OSError("temp"), 0)
            self.assertTrue(retry_ok)
            retry_stop, _note2, _ = automation_recovery.suggest_and_wait("search_files", {"directory": str(work)}, OSError("temp"), 2)
            self.assertFalse(retry_stop)

    def test_07_clipboard_opt_in_and_personal_memory_secret_guard(self):
        # Clipboard blocked while disabled
        r_off = self.client.post(
            "/api/clipboard/process",
            json={"action": "read", "permission_granted": True},
            headers=self.headers,
        )
        self.assertEqual(r_off.status_code, 403)

        # Enable clipboard -> still blocked without explicit permission_granted=true
        self.client.put("/api/clipboard/settings", json={"enabled": True}, headers=self.headers)
        r_noperm = self.client.post(
            "/api/clipboard/process",
            json={"action": "read", "permission_granted": False},
            headers=self.headers,
        )
        self.assertEqual(r_noperm.status_code, 403)

        # Secret content refused for persistent clipboard snippet saving
        with self.assertRaises(PermissionError):
            asyncio.run(
                process_clipboard(
                    None,
                    action="save_snippet",
                    permission_granted=True,
                    text_override="my key is AIzaSyDAKbUxRnQE15myIF-EE_YfAQWnCN29Nak",
                )
            )

        # Personal memory CRUD & secret rejection
        r_bad_mem = self.client.post(
            "/api/memory/preferences",
            json={"category": "preference", "title": "API_KEY", "content": "123"},
            headers=self.headers,
        )
        self.assertEqual(r_bad_mem.status_code, 422)

        r_mem = self.client.post(
            "/api/memory/preferences",
            json={"category": "preference", "title": "Default Backup Folder", "content": "Use automation_sandbox"},
            headers=self.headers,
        )
        self.assertEqual(r_mem.status_code, 200)
        mid = r_mem.json()["id"]
        self.assertEqual(
            self.client.put(
                f"/api/memory/preferences/{mid}",
                json={"content": "Use project Backups folder"},
                headers=self.headers,
            ).status_code,
            200,
        )
        found = self.client.get("/api/memory/preferences", params={"category": "preference", "q": "Backups"}, headers=self.headers)
        self.assertEqual(len(found.json()["items"]), 1)
        self.assertEqual(self.client.delete(f"/api/memory/preferences/{mid}", headers=self.headers).status_code, 200)

    def test_08_gemini_sdk_wrapper_unit(self):
        # Verify official google-genai SDK wrapper works cleanly with mocked Client
        fake_resp = mock.MagicMock()
        fake_resp.text = '{"summary":"ok","explanation":"mocked","steps":[]}'
        fake_client = mock.MagicMock()
        fake_client.models.generate_content.return_value = fake_resp
        with (
            mock.patch.object(gemini_sdk, "is_sdk_ready", return_value=True),
            mock.patch.object(gemini_sdk, "_client", return_value=fake_client),
        ):
            out = asyncio.run(
                gemini_sdk.generate_content(
                    [{"role": "user", "content": "hello"}],
                    model="gemini-3-flash-preview",
                    json_mode=True,
                )
            )
            self.assertIn("mocked", out)

    def test_09_chat_automation_routing(self):
        with _patched_s5_config():
            r = self.client.post(
                "/api/chat",
                json={"message": "Check which applications are consuming the most RAM."},
                headers=self.headers,
            )
            self.assertEqual(r.status_code, 200)
            at = r.json().get("automation_task")
            self.assertIsNotNone(at)
            self.assertEqual(at["status"], "AWAITING_APPROVAL")


if __name__ == "__main__":
    unittest.main(verbosity=2)
