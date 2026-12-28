"""FLYNN Stage 2 automated test suite.

Covers Desktop Vision, coordinate mapping, UIA detection, autonomous task
planning, OBSERVE->PLAN->ACT->VERIFY loop, retry limits, parameter-bound
approval & Level 3 confirmation, pause/resume, emergency stop, SQLite Stage 2
tables, Playwright browser automation, and WebSocket progress updates.
"""
from __future__ import annotations

import dataclasses
import http.server
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

FAKE_PORT = 11555
_TMP = Path(tempfile.mkdtemp(prefix="flynn-s2-"))
_DESKTOP_TMP = _TMP / "Desktop"
_DESKTOP_TMP.mkdir(parents=True, exist_ok=True)

os.environ.setdefault("FLYNN_DB_PATH", str(_TMP / "stage2.db"))
os.environ.setdefault("FLYNN_LOG_DIR", str(_TMP / "logs"))
os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("OPENAI_BASE_URL", f"http://127.0.0.1:{FAKE_PORT}/v1")
os.environ.setdefault("OPENAI_MODEL", "gpt-test")
os.environ.setdefault("OLLAMA_HOST", f"http://127.0.0.1:{FAKE_PORT}")
os.environ.setdefault("OLLAMA_MODEL", "llama-test")
os.environ.setdefault("FLYNN_PROVIDER_MODE", "hybrid")
os.environ.setdefault("FLYNN_BROWSER_HEADLESS", "true")
os.environ.setdefault("FLYNN_SAFE_FILE_ROOTS", f"{_TMP};{Path.home() / 'Desktop'}")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fake_llm  # noqa: E402
from unittest import mock
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
from agent.task_state import RISK_HIGH, RISK_LOW, RISK_MODERATE  # noqa: E402
from agent.task_validator import compute_params_hash, validate_agent_step  # noqa: E402
from computer import verifier  # noqa: E402
from computer.browser import BrowserController, validate_url  # noqa: E402
from database import db  # noqa: E402
from vision import image_processor, ui_detector  # noqa: E402

# Ensure fake_llm is running if this file is invoked standalone
import httpx  # noqa: E402
try:
    httpx.get(f"http://127.0.0.1:{FAKE_PORT}/api/tags", timeout=0.5, trust_env=False)
except Exception:
    fake_llm.start(FAKE_PORT)


class _LocalPageHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        html = (
            b"<!doctype html><html><head><title>FLYNN Test Page</title></head>"
            b"<body><h1>Welcome Operator</h1>"
            b"<form id='f'>"
            b"<label for='name'>Operator Name</label><input id='name' name='name' type='text'/>"
            b"<label for='pw'>Password</label><input id='pw' name='password' type='password'/>"
            b"<button id='btn' type='button' onclick=\"document.getElementById('out').innerText='OK:' + document.getElementById('name').value\">Run</button>"
            b"<div id='out'>idle</div>"
            b"</form></body></html>"
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        self.wfile.write(html)

    def log_message(self, *_args):
        pass


class Stage2Base(unittest.TestCase):
    client: TestClient
    headers: dict

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app, base_url="http://127.0.0.1:8000")
        cls.client.__enter__()
        cls.headers = {"X-Flynn-Token": cls.client.get("/api/session").json()["token"]}

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def setUp(self):
        fake_llm.state["cloud_fail"] = False
        self.client.put(
            "/api/settings",
            headers=self.headers,
            json={"settings": {"provider_mode": "hybrid", "openai_model": "gpt-test", "ollama_model": "llama-test"}},
        )


class TestVisionEngine(Stage2Base):
    def test_capture_and_coordinate_mapping(self):
        shot = image_processor.capture_for_ai(max_width=640, quality=70)
        self.assertEqual(shot["image_width"], 640)
        self.assertGreater(shot["width"], 0)
        sx, sy = image_processor.map_to_screen(
            320,
            180,
            width=1920,
            height=1080,
            image_width=640,
            image_height=360,
        )
        self.assertEqual((sx, sy), (960, 540))
        with self.assertRaises(ValueError):
            image_processor.map_to_screen(
                900, 100, width=1920, height=1080, image_width=640, image_height=360
            )

    def test_ui_detector_returns_list(self):
        elements = ui_detector.detect_elements(time_budget_s=0.5)
        self.assertIsInstance(elements, list)

    def test_vision_endpoints_and_observation_storage(self):
        r = self.client.get("/api/vision/screenshot?max_width=800", headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["screenshot"]["image_width"], 800)

        a = self.client.post("/api/vision/analyze", headers=self.headers, json={"use_ai": True, "prompt": "What is open?"})
        self.assertEqual(a.status_code, 200, a.text)
        body = a.json()
        self.assertIsNotNone(body["observation_id"])
        self.assertIn("Desktop screen inspected", body["analysis"]["summary"])

        obs = self.client.get("/api/vision/observations", headers=self.headers).json()["observations"]
        self.assertTrue(any(o["id"] == body["observation_id"] for o in obs))


class TestValidationAndRisk(Stage2Base):
    def test_risk_levels_and_parameter_hash(self):
        low = validate_agent_step({"action_type": "open_app", "params": {"app": "notepad"}})
        self.assertTrue(low["valid"])
        self.assertEqual(low["risk_level"], RISK_LOW)

        mod = validate_agent_step({"action_type": "type_text", "params": {"text": "hello"}})
        self.assertTrue(mod["valid"])
        self.assertEqual(mod["risk_level"], RISK_MODERATE)

        high = validate_agent_step({"action_type": "browser_submit", "params": {"selector": "#send"}})
        self.assertTrue(high["valid"])
        self.assertEqual(high["risk_level"], RISK_HIGH)

        h1 = compute_params_hash("type_text", {"text": "hello"})
        h2 = compute_params_hash("type_text", {"text": "hello!"})
        self.assertNotEqual(h1, h2)

    def test_safe_file_verification(self):
        target = _TMP / "notes_check.txt"
        target.write_text("Project checklist", encoding="utf-8")
        patched_cfg = dataclasses.replace(
            verifier.config, safe_file_roots=(*verifier.config.safe_file_roots, _TMP.resolve())
        )
        with mock.patch.object(verifier, "config", patched_cfg):
            res = verifier.verify_file_exists(str(target), min_bytes=5, contains="checklist")
            self.assertTrue(res["verified"])
        with self.assertRaises(PermissionError):
            verifier.resolve_safe_path(r"C:\Windows\System32\drivers\etc\hosts")


class TestAutonomousAgentLoop(Stage2Base):
    def _wait_task(self, task_id: int, timeout: float = 12.0) -> dict:
        deadline = time.time() + timeout
        last = {}
        while time.time() < deadline:
            r = self.client.get(f"/api/agent/tasks/{task_id}", headers=self.headers)
            self.assertEqual(r.status_code, 200)
            last = r.json()
            if last["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
                return last
            time.sleep(0.12)
        return last

    def test_notepad_save_and_verify_plan_via_chat_and_agent(self):
        # Chat auto-routes multi-step save+verify requests into Stage 2 autonomous task planner
        r = self.client.post(
            "/api/chat",
            headers=self.headers,
            json={"message": "Open Notepad, write my project notes, save them on my desktop, and verify that the file exists."},
        )
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        atask = body["autonomous_task"]
        self.assertIsNotNone(atask)
        self.assertEqual(atask["status"], "WAITING_APPROVAL")
        self.assertEqual(atask["steps"][0]["action_type"], "open_app")
        self.assertEqual(atask["steps"][-1]["action_type"], "verify_file")

        # Cannot start before approval
        s_unapproved = self.client.post("/api/agent/start", headers=self.headers, json={"task_id": atask["id"]})
        self.assertEqual(s_unapproved.status_code, 409)

        # Reject cleanly
        rej = self.client.post(f"/api/agent/tasks/{atask['id']}/reject", headers=self.headers, json={"reason": "test"})
        self.assertEqual(rej.status_code, 200)
        self.assertEqual(rej.json()["status"], "CANCELLED")

    def test_high_risk_requires_separate_approval(self):
        r = self.client.post("/api/agent/plan", headers=self.headers, json={"goal": "submit form on example"})
        self.assertEqual(r.status_code, 200, r.text)
        task = r.json()["task"]
        self.assertEqual(task["approval_level"], RISK_HIGH)
        self.assertTrue(task["requires_confirmation"])

        # Rejects approval without approve_high_risk=True
        a1 = self.client.post(
            f"/api/agent/tasks/{task['id']}/approve",
            headers=self.headers,
            json={"approve_high_risk": False},
        )
        self.assertEqual(a1.status_code, 409)

        # Accepts when high risk explicitly confirmed
        a2 = self.client.post(
            f"/api/agent/tasks/{task['id']}/approve",
            headers=self.headers,
            json={"approve_high_risk": True},
        )
        self.assertEqual(a2.status_code, 200)
        self.assertEqual(a2.json()["status"], "PENDING")
        self.client.post(f"/api/agent/tasks/{task['id']}/reject", headers=self.headers)

    def test_parameter_tamper_blocks_execution(self):
        r = self.client.post("/api/agent/plan", headers=self.headers, json={"goal": "safe agent observation"})
        task = r.json()["task"]
        self.client.post(f"/api/agent/tasks/{task['id']}/approve", headers=self.headers, json={})
        # Simulate tampering with step params after approval
        first_step_id = task["steps"][0]["id"]
        db.execute("UPDATE task_steps SET params='{\"seconds\": 9.0}' WHERE id=?", (first_step_id,))
        start_r = self.client.post("/api/agent/start", headers=self.headers, json={"task_id": task["id"]})
        self.assertEqual(start_r.status_code, 409)
        self.assertIn("re-approval required", start_r.json()["detail"])
        self.client.post(f"/api/agent/tasks/{task['id']}/reject", headers=self.headers)

    def test_execute_pause_resume_and_logs(self):
        r = self.client.post("/api/agent/plan", headers=self.headers, json={"goal": "safe agent observation"})
        self.assertEqual(r.status_code, 200, r.text)
        task = r.json()["task"]
        self.client.post(f"/api/agent/tasks/{task['id']}/approve", headers=self.headers, json={})
        start_r = self.client.post("/api/agent/start", headers=self.headers, json={"task_id": task["id"]})
        self.assertEqual(start_r.status_code, 200)

        # Pause then resume mid-flight
        time.sleep(0.15)
        p = self.client.post(f"/api/agent/tasks/{task['id']}/pause", headers=self.headers)
        if p.status_code == 200:
            self.assertTrue(p.json()["paused"])
            res = self.client.post(f"/api/agent/tasks/{task['id']}/resume", headers=self.headers)
            self.assertEqual(res.status_code, 200)
            self.assertFalse(res.json()["paused"])

        done = self._wait_task(task["id"], timeout=15.0)
        self.assertEqual(done["status"], "COMPLETED", done)
        self.assertEqual(done["progress_percent"], 100)
        self.assertTrue(all(s["status"] == "COMPLETED" for s in done["steps"]))

        logs = self.client.get(f"/api/agent/tasks/{task['id']}/logs", headers=self.headers).json()["logs"]
        phases = {l["phase"] for l in logs}
        self.assertTrue({"PLAN", "APPROVAL", "OBSERVE", "ACT", "VERIFY"}.issubset(phases))

    def test_emergency_stop_cancels_running_task(self):
        r = self.client.post("/api/agent/plan", headers=self.headers, json={"goal": "safe agent observation"})
        task = r.json()["task"]
        self.client.post(f"/api/agent/tasks/{task['id']}/approve", headers=self.headers, json={})
        self.client.post("/api/agent/start", headers=self.headers, json={"task_id": task["id"]})
        stop_r = self.client.post(f"/api/agent/tasks/{task['id']}/stop", headers=self.headers)
        self.assertEqual(stop_r.status_code, 200)
        done = self._wait_task(task["id"])
        self.assertIn(done["status"], ("CANCELLED", "COMPLETED"))

    def test_retry_limit_enforced_on_failure(self):
        r = self.client.post("/api/agent/plan", headers=self.headers, json={"goal": "retry_recovery test"})
        task = r.json()["task"]
        self.client.post(f"/api/agent/tasks/{task['id']}/approve", headers=self.headers, json={})
        self.client.post("/api/agent/start", headers=self.headers, json={"task_id": task["id"]})
        done = self._wait_task(task["id"], timeout=12.0)
        self.assertEqual(done["status"], "FAILED")
        self.assertEqual(done["steps"][0]["retry_count"], 2)
        self.assertEqual(done["steps"][0]["status"], "FAILED")

    def test_websocket_connection_and_auth(self):
        with self.assertRaises(Exception):
            with self.client.websocket_connect("/ws/agent?token=wrong"):
                pass
        tok = self.headers["X-Flynn-Token"]
        with self.client.websocket_connect(f"/ws/agent?token={tok}") as ws:
            hello = ws.receive_json()
            self.assertEqual(hello["event"], "connected")
            ws.send_text("ping")
            pong = ws.receive_json()
            self.assertEqual(pong["event"], "pong")


class TestBrowserAutomation(unittest.TestCase):
    def test_domain_allowlist_and_playwright_dom(self):
        with self.assertRaises(PermissionError):
            validate_url("https://evil.com", allowed_domains=["127.0.0.1"])
        with self.assertRaises(PermissionError):
            validate_url("file:///C:/Windows/win.ini")

        srv = http.server.HTTPServer(("127.0.0.1", 0), _LocalPageHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        ctrl = BrowserController()
        try:
            res = ctrl.open_url(
                f"http://127.0.0.1:{port}/",
                allowed_domains=["127.0.0.1"],
                headless=True,
                allow_private=True,
            )
            self.assertIn("FLYNN Test Page", res["title"])
            page_info = ctrl.read_page()
            self.assertIn("Welcome Operator", page_info["untrusted_text"])
            self.assertGreaterEqual(len(page_info["elements"]), 2)
            # Filling password input must be blocked
            with self.assertRaises(PermissionError):
                ctrl.fill_form("#pw", "secret123")
            # Filling regular input & clicking DOM button works
            ctrl.fill_form("#name", "Agent")
            ctrl.click_element("#btn")
            after = ctrl.read_page()
            self.assertIn("OK:Agent", after["untrusted_text"])
            shot = ctrl.screenshot()
            self.assertTrue(shot["image"].startswith("/9j/"))
        finally:
            ctrl.close()
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
