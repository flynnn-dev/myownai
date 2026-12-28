"""End-to-end live-process test for FLYNN AI.

Spawns real uvicorn server processes over TCP (including a server restart)
to verify SPA static asset serving, session token rotation, and SQLite
persistence of settings, preferences, conversation history, and action tasks.
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import httpx

PROJECT_DIR = Path(__file__).resolve().parents[2]
PYTHON = PROJECT_DIR / ".venv" / "Scripts" / "python.exe"


class TestLiveServerPersistence(unittest.TestCase):
    def test_spa_assets_and_restart_persistence(self):
        tmp = tempfile.mkdtemp(prefix="flynn-e2e-")
        env = {
            **os.environ,
            "FLYNN_DB_PATH": os.path.join(tmp, "e2e.db"),
            "FLYNN_LOG_DIR": os.path.join(tmp, "logs"),
            "FLYNN_PORT": "8025",
            "OPENAI_API_KEY": "test-key",
            "OPENAI_BASE_URL": "http://127.0.0.1:11557/v1",
            "OPENAI_MODEL": "gpt-test",
            "OLLAMA_HOST": "http://127.0.0.1:11557",
            "OLLAMA_MODEL": "llama-test",
        }
        fake_proc = subprocess.Popen(
            [str(PYTHON), str(PROJECT_DIR / "backend" / "tests" / "fake_llm.py"), "11557"],
            cwd=str(PROJECT_DIR),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        def start_flynn():
            proc = subprocess.Popen(
                [str(PYTHON), str(PROJECT_DIR / "backend" / "main.py")],
                cwd=str(PROJECT_DIR),
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            client = httpx.Client(base_url="http://127.0.0.1:8025", trust_env=False, timeout=10)
            for _ in range(50):
                try:
                    if client.get("/api/health").status_code == 200:
                        return proc, client
                except Exception:
                    time.sleep(0.15)
            proc.terminate()
            raise RuntimeError("FLYNN failed to start in time.")

        p1 = p2 = None
        c1 = c2 = None
        try:
            # Wait for fake LLM to accept connections
            llm_client = httpx.Client(base_url="http://127.0.0.1:11557", trust_env=False, timeout=5)
            for _ in range(40):
                try:
                    if llm_client.get("/api/tags").status_code == 200:
                        break
                except Exception:
                    time.sleep(0.1)
            llm_client.close()

            p1, c1 = start_flynn()
            html = c1.get("/").text
            self.assertIn("FLYNN AI", html)
            assets = re.findall(r'(/assets/[^"\'>]+)', html)
            self.assertGreaterEqual(len(assets), 2)
            for asset in assets:
                ar = c1.get(asset)
                self.assertEqual(ar.status_code, 200, f"Asset failed: {asset}")

            tok1 = c1.get("/api/session").json()["token"]
            h1 = {"X-Flynn-Token": tok1}

            r = c1.put(
                "/api/settings",
                headers=h1,
                json={"settings": {"provider_mode": "local", "tts_rate": 1.25}, "preferences": {"user_name": "Kevin"}},
            )
            self.assertEqual(r.status_code, 200)

            chat_r = c1.post(
                "/api/chat",
                headers=h1,
                json={"message": "Flynn, open Notepad and write Hello, this is my personal AI."},
            )
            self.assertEqual(chat_r.status_code, 200)
            cid = chat_r.json()["conversation_id"]
            tid = chat_r.json()["task"]["id"]
            self.assertEqual(chat_r.json()["provider"]["name"], "local")
            self.assertEqual(chat_r.json()["task"]["status"], "pending_approval")

            c1.close()
            p1.terminate()
            p1.wait(timeout=5)
            p1 = None

            # Start a fresh server instance against the same SQLite DB
            p2, c2 = start_flynn()
            self.assertEqual(c2.get("/api/settings", headers=h1).status_code, 401)
            tok2 = c2.get("/api/session").json()["token"]
            h2 = {"X-Flynn-Token": tok2}

            s2 = c2.get("/api/settings", headers=h2).json()
            self.assertEqual(s2["settings"]["provider_mode"], "local")
            self.assertEqual(s2["settings"]["tts_rate"], 1.25)
            self.assertEqual(s2["preferences"]["user_name"], "Kevin")

            hist2 = c2.get(f"/api/history?conversation_id={cid}", headers=h2).json()
            self.assertEqual(len(hist2["messages"]), 2)
            task2 = c2.get(f"/api/actions/tasks/{tid}", headers=h2).json()
            self.assertEqual(task2["status"], "pending_approval")
            c2.close()
        finally:
            for p in (p1, p2, fake_proc):
                if p is not None and p.poll() is None:
                    p.terminate()
                    p.wait(timeout=5)

    def test_browser_ui_stage2_end_to_end(self):
        from playwright.sync_api import sync_playwright

        tmp = tempfile.mkdtemp(prefix="flynn-ui-")
        env = {
            **os.environ,
            "FLYNN_DB_PATH": os.path.join(tmp, "ui.db"),
            "FLYNN_LOG_DIR": os.path.join(tmp, "logs"),
            "FLYNN_PORT": "8026",
            "OPENAI_API_KEY": "test-key",
            "OPENAI_BASE_URL": "http://127.0.0.1:11558/v1",
            "OPENAI_MODEL": "gpt-test",
            "OLLAMA_HOST": "http://127.0.0.1:11558",
            "OLLAMA_MODEL": "llama-test",
        }
        fake_proc = subprocess.Popen(
            [str(PYTHON), str(PROJECT_DIR / "backend" / "tests" / "fake_llm.py"), "11558"],
            cwd=str(PROJECT_DIR),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        flynn_proc = None
        try:
            llm_client = httpx.Client(base_url="http://127.0.0.1:11558", trust_env=False, timeout=5)
            for _ in range(40):
                try:
                    if llm_client.get("/api/tags").status_code == 200:
                        break
                except Exception:
                    time.sleep(0.1)
            llm_client.close()

            flynn_proc = subprocess.Popen(
                [str(PYTHON), str(PROJECT_DIR / "backend" / "main.py")],
                cwd=str(PROJECT_DIR),
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            hc = httpx.Client(base_url="http://127.0.0.1:8026", trust_env=False, timeout=5)
            for _ in range(50):
                try:
                    if hc.get("/api/health").status_code == 200:
                        break
                except Exception:
                    time.sleep(0.15)
            hc.close()

            pw = sync_playwright().start()
            browser = None
            try:
                for channel in ("chrome", "msedge", None):
                    try:
                        kw = {"headless": True}
                        if channel:
                            kw["channel"] = channel
                        browser = pw.chromium.launch(**kw)
                        break
                    except Exception:
                        continue
                self.assertIsNotNone(browser)
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors = []
                page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
                page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

                page.goto("http://127.0.0.1:8026/", wait_until="networkidle")
                page.get_by_text("FLYNN", exact=True).wait_for(timeout=8000)
                page.get_by_text("Live WS").wait_for(timeout=8000)

                # 1. Desktop Vision Analyze button
                page.get_by_role("button", name="Analyze").click()
                page.get_by_text("Desktop screen inspected successfully.").wait_for(timeout=8000)

                # 2. Chat auto-proposes Stage 2 Notepad+Save+Verify plan -> opens Approval Dialog -> Reject
                chat_box = page.get_by_placeholder("Command FLYNN... (Enter to send, Shift+Enter for new line)")
                chat_box.fill("Open Notepad, write my project notes, save them on my desktop, and verify that the file exists.")
                page.get_by_role("button", name="Send").click()
                page.get_by_text("Approve Autonomous Task #").wait_for(timeout=8000)
                page.get_by_role("button", name="Reject Plan").click()
                page.get_by_text("Cancelled").first.wait_for(timeout=8000)

                # 3. Autonomous Task Center: Plan safe observation -> Approve & Execute -> Live WS completes to 100%
                goal_input = page.get_by_placeholder("Give FLYNN a multi-step desktop or browser goal...")
                goal_input.fill("Observe and summarize my current desktop screen.")
                page.get_by_role("button", name="Plan Task").click()
                page.get_by_text("Approve Autonomous Task #").wait_for(timeout=8000)
                page.get_by_role("button", name="Approve & Execute").click()
                page.get_by_text("100%").wait_for(timeout=15000)
                page.get_by_text("Completed", exact=True).first.wait_for(timeout=8000)

                # 4. Open Settings modal and check Stage 3 Browser Control & Research workspaces
                page.get_by_role("button", name="Settings").click()
                page.get_by_text("FLYNN Configuration").wait_for(timeout=5000)
                page.get_by_role("button", name="Close").click()

                # 5. Stage 3 UI: Browser Control launch/close + Web Research & Comparison workspace
                page.get_by_role("button", name="Browser Control").click()
                page.get_by_text("Persistent Profile").wait_for(timeout=5000)
                page.get_by_role("button", name="Launch").click()
                page.get_by_text("Open", exact=False).first.wait_for(timeout=10000)
                page.get_by_role("button", name="Close", exact=True).click()

                page.get_by_role("button", name="Research & Compare").click()
                page.get_by_text("Web Research Center").wait_for(timeout=5000)
                page.get_by_text("Comparison Workspace").wait_for(timeout=5000)

                # 6. Stage 4 UI: Developer Workspace tab renders cleanly
                page.get_by_role("button", name="Developer Workspace").click()
                page.get_by_text("Project Manager").wait_for(timeout=5000)
                page.get_by_text("Engineering Agent").wait_for(timeout=5000)
                page.get_by_role("button", name="Terminal").click()
                page.get_by_text("Controlled Terminal").wait_for(timeout=5000)
                page.get_by_role("button", name="Testing").click()
                page.get_by_text("Testing & Build Center").wait_for(timeout=5000)
                page.get_by_role("button", name="Git").click()
                page.get_by_text("This workspace is not currently a Git repository.").wait_for(timeout=5000)

                # 7. Stage 5 UI: Automation & Productivity workspace renders cleanly
                page.get_by_role("button", name="Automation & Productivity").click()
                page.get_by_text("Automation Center").wait_for(timeout=5000)
                page.get_by_role("button", name="Workflows").click()
                page.get_by_text("Workflow Builder").wait_for(timeout=5000)
                page.get_by_role("button", name="Files").click()
                page.get_by_text("File Manager Agent").wait_for(timeout=5000)
                page.get_by_role("button", name="Apps").click()
                page.get_by_text("Application Manager").wait_for(timeout=5000)
                page.get_by_role("button", name="Scheduler").click()
                page.get_by_text("Task Scheduler").wait_for(timeout=5000)
                page.get_by_role("button", name="Memory", exact=True).last.click()
                page.get_by_text("Personal Memory & Clipboard").wait_for(timeout=5000)
                page.get_by_role("button", name="Activity Log").click()
                page.get_by_text("Automation Activity Log").wait_for(timeout=5000)

                # 8. Stage 6 Ultimate UI: Ultimate Intelligence workspace & all 7 sub-tabs render cleanly
                page.get_by_role("button", name="Ultimate Intelligence").click()
                page.get_by_text("Voice Control Center").wait_for(timeout=5000)
                page.get_by_role("button", name="Multimodal").click()
                page.get_by_text("Multimodal Workspace").wait_for(timeout=5000)
                page.get_by_role("button", name="Screen Intel").click()
                page.get_by_text("Screen Intelligence").wait_for(timeout=5000)
                page.get_by_role("button", name="Agents", exact=True).click()
                page.get_by_text("Agent Control Center").wait_for(timeout=5000)
                page.get_by_role("button", name="Long-Term Memory").click()
                page.get_by_text("Long-Term Memory Center").wait_for(timeout=5000)
                page.get_by_role("button", name="Notifications", exact=True).click()
                page.get_by_text("Proactive Notifications").wait_for(timeout=5000)
                page.get_by_role("button", name="Intelligence", exact=True).click()
                page.get_by_text("Intelligence, Personality & Resources").wait_for(timeout=5000)

                self.assertEqual(errors, [], f"Unexpected browser errors: {errors}")
            finally:
                if browser is not None:
                    browser.close()
                pw.stop()
        finally:
            for p in (flynn_proc, fake_proc):
                if p is not None and p.poll() is None:
                    p.terminate()
                    p.wait(timeout=5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
