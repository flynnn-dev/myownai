"""FLYNN backend test suite (stdlib unittest - no extra dependencies).

Run from the project root:
    .\\.venv\\Scripts\\python.exe -m unittest discover -s backend\\tests -v

The suite never moves the mouse or types: the only plan it executes is
"wait + screenshot", which is harmless.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

FAKE_PORT = 11555
_TMP = Path(tempfile.mkdtemp(prefix="flynn-test-"))
os.environ.update({
    "FLYNN_DB_PATH": str(_TMP / "test.db"),
    "FLYNN_LOG_DIR": str(_TMP / "logs"),
    "OPENAI_API_KEY": "test-key",
    "OPENAI_BASE_URL": f"http://127.0.0.1:{FAKE_PORT}/v1",
    "OPENAI_MODEL": "gpt-test",
    "OLLAMA_HOST": f"http://127.0.0.1:{FAKE_PORT}",
    "OLLAMA_MODEL": "llama-test",
    "FLYNN_PROVIDER_MODE": "hybrid",
    "NO_PROXY": "127.0.0.1,localhost",
    "no_proxy": "127.0.0.1,localhost",
})
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fake_llm  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
from ai.planner import parse_model_output  # noqa: E402
from computer.actions import validate_action  # noqa: E402
from database import Database  # noqa: E402
from memory.conversation import redact_secrets  # noqa: E402

fake_llm.start(FAKE_PORT)


class Base(unittest.TestCase):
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
        fake_llm.state.update(cloud_fail=False)
        self.put_settings(provider_mode="hybrid", openai_model="gpt-test", ollama_model="llama-test")

    def put_settings(self, **settings):
        r = self.client.put("/api/settings", headers=self.headers, json={"settings": settings})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def chat(self, message, **extra):
        return self.client.post("/api/chat", headers=self.headers, json={"message": message, **extra})


class TestSecurity(Base):
    def test_token_required(self):
        self.assertEqual(self.client.get("/api/system").status_code, 401)
        self.assertEqual(self.client.get("/api/system", headers={"X-Flynn-Token": "wrong"}).status_code, 401)

    def test_health_public(self):
        self.assertEqual(self.client.get("/api/health").json()["status"], "ok")

    def test_cross_origin_blocked(self):
        r = self.client.post("/api/actions/stop", headers={**self.headers, "Origin": "https://evil.example"})
        self.assertEqual(r.status_code, 403)

    def test_dns_rebinding_blocked(self):
        self.assertEqual(self.client.get("/api/health", headers={"Host": "attacker.com"}).status_code, 403)

    def test_session_cross_site_blocked(self):
        r = self.client.get("/api/session", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(r.status_code, 403)

    def test_secrets_redacted(self):
        self.assertNotIn("sk-abcdefghijklmnop1234", redact_secrets("my key is sk-abcdefghijklmnop1234"))
        self.assertIn("[REDACTED]", redact_secrets("password: hunter2"))


class TestValidation(Base):
    def test_valid_actions(self):
        for raw in [
            {"type": "open_app", "params": {"app": "Notepad"}},
            {"type": "open_app", "params": {"app": "calc"}},
            {"type": "type_text", "params": {"text": "Hello\nworld"}},
            {"type": "press_key", "params": {"key": "Enter"}},
            {"type": "hotkey", "params": {"keys": ["ctrl", "s"]}},
            {"type": "hotkey", "params": {"keys": "ctrl+shift+n"}},
            {"type": "mouse_move", "params": {"x": 100, "y": 100}},
            {"type": "click", "params": {"x": 10, "y": 10, "button": "right"}},
            {"type": "click", "params": {}},
            {"type": "double_click", "params": {"x": 50, "y": 60}},
            {"type": "scroll", "params": {"amount": -3}},
            {"type": "wait", "params": {"seconds": 1}},
            {"type": "screenshot", "params": {}},
        ]:
            with self.subTest(raw=raw):
                res = validate_action(raw)
                self.assertTrue(res["valid"], res["validation_error"])
                self.assertTrue(res["description"])

    def test_invalid_actions(self):
        for raw in [
            {"type": "run_shell", "params": {"cmd": "dir"}},
            {"type": "open_app", "params": {"app": "cmd"}},
            {"type": "open_app", "params": {"app": "powershell"}},
            {"type": "open_app", "params": {"app": "C:\\Windows\\System32\\cmd.exe"}},
            {"type": "hotkey", "params": {"keys": ["win", "r"]}},
            {"type": "hotkey", "params": {"keys": ["win", "x"]}},
            {"type": "press_key", "params": {"key": "notakey"}},
            {"type": "mouse_move", "params": {"x": -5, "y": 10}},
            {"type": "mouse_move", "params": {"x": 999999, "y": 10}},
            {"type": "click", "params": {"x": 10}},
            {"type": "type_text", "params": {"text": ""}},
            {"type": "type_text", "params": {"text": "bad\x00char"}},
            {"type": "type_text", "params": {"text": "x" * 100000}},
            {"type": "wait", "params": {"seconds": 60}},
            {"type": "scroll", "params": {"amount": 0}},
            "not an object",
        ]:
            with self.subTest(raw=raw):
                self.assertFalse(validate_action(raw)["valid"])

    def test_destructive_flagged(self):
        self.assertEqual(validate_action({"type": "hotkey", "params": {"keys": ["alt", "f4"]}})["risk"], "destructive")
        self.assertEqual(validate_action({"type": "press_key", "params": {"key": "delete"}})["risk"], "destructive")

    def test_parse_model_output(self):
        self.assertEqual(parse_model_output('```json\n{"reply": "hi", "actions": []}\n```')[0]["reply"], "hi")
        self.assertEqual(parse_model_output('Sure: {"reply": "x"} ok')[0]["reply"], "x")
        self.assertFalse(parse_model_output("plain text")[1])


class TestProviders(Base):
    def test_cloud_mode(self):
        self.put_settings(provider_mode="cloud")
        r = self.chat("hi there")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["provider"]["name"], "cloud")
        self.assertTrue(r.json()["assistant_message"]["content"].startswith("[cloud]"))

    def test_local_mode(self):
        self.put_settings(provider_mode="local")
        r = self.chat("hi there")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["provider"]["name"], "local")

    def test_hybrid_fallback(self):
        fake_llm.state["cloud_fail"] = True
        r = self.chat("hi there")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["provider"]["name"], "local")
        self.assertTrue(body["provider"]["fallback_used"])
        self.assertTrue(any("OpenAI" in e for e in body["provider"]["errors"]))

    def test_cloud_only_failure_is_503(self):
        fake_llm.state["cloud_fail"] = True
        self.put_settings(provider_mode="cloud")
        r = self.chat("hi there")
        self.assertEqual(r.status_code, 503)
        self.assertIn("No AI provider", r.json()["detail"]["message"])

    def test_missing_local_model(self):
        self.put_settings(provider_mode="local", ollama_model="not-installed")
        r = self.chat("hi")
        self.assertEqual(r.status_code, 503)
        self.assertIn("ollama pull not-installed", r.json()["detail"]["message"])

    def test_status_and_models(self):
        st = self.client.get("/api/providers/status?force=true", headers=self.headers).json()
        self.assertTrue(st["providers"]["cloud"]["available"])
        self.assertTrue(st["providers"]["local"]["available"])
        self.assertEqual(st["active"], "cloud")
        models = self.client.get("/api/providers/cloud/models", headers=self.headers).json()["models"]
        self.assertIn("gpt-test", models)
        self.assertNotIn("text-embedding-3-small", models)
        self.assertEqual(self.client.get("/api/providers/local/models", headers=self.headers).json()["models"],
                         ["llama-test:latest"])

    def test_invalid_settings_rejected(self):
        r = self.client.put("/api/settings", headers=self.headers, json={"settings": {"provider_mode": "magic"}})
        self.assertEqual(r.status_code, 422)
        r = self.client.put("/api/settings", headers=self.headers, json={"settings": {"openai_model": "a b; rm"}})
        self.assertEqual(r.status_code, 422)


class TestApprovalWorkflow(Base):
    def test_plan_proposed_not_executed(self):
        r = self.chat("Flynn, open Notepad and write Hello, this is my personal AI.")
        self.assertEqual(r.status_code, 200, r.text)
        task = r.json()["task"]
        self.assertEqual(task["status"], "pending_approval")
        self.assertEqual([a["type"] for a in task["actions"]], ["open_app", "type_text"])
        self.assertEqual(task["actions"][1]["params"]["text"], "Hello, this is my personal AI.")
        self.assertTrue(all(a["status"] == "pending" for a in task["actions"]))
        # Execute without approval must be refused.
        r = self.client.post("/api/actions/execute", headers=self.headers, json={"task_id": task["id"]})
        self.assertEqual(r.status_code, 409)
        # Reject it.
        r = self.client.post("/api/actions/reject", headers=self.headers, json={"task_id": task["id"]})
        self.assertEqual(r.json()["status"], "rejected")
        self.assertEqual(self.client.post("/api/actions/approve", headers=self.headers,
                                          json={"task_id": task["id"]}).status_code, 409)

    def test_invalid_plan_cannot_be_approved(self):
        task = self.chat("badplan").json()["task"]
        self.assertEqual(task["status"], "invalid")
        self.assertFalse(any(a["valid"] for a in task["actions"]))
        r = self.client.post("/api/actions/approve", headers=self.headers, json={"task_id": task["id"]})
        self.assertEqual(r.status_code, 422)

    def test_destructive_requires_confirmation(self):
        task = self.chat("destroy the window").json()["task"]
        self.assertTrue(task["requires_confirmation"])
        r = self.client.post("/api/actions/approve", headers=self.headers, json={"task_id": task["id"]})
        self.assertEqual(r.status_code, 409)
        r = self.client.post("/api/actions/approve", headers=self.headers,
                             json={"task_id": task["id"], "confirm_destructive": True})
        self.assertEqual(r.json()["status"], "approved")
        self.client.post("/api/actions/reject", headers=self.headers, json={"task_id": task["id"]})

    def test_approve_and_execute_harmless(self):
        r = self.chat("do something harmless")
        task = r.json()["task"]
        conv = r.json()["conversation_id"]
        r = self.client.post("/api/actions/approve", headers=self.headers, json={"task_id": task["id"]})
        self.assertEqual(r.json()["status"], "approved")
        r = self.client.post("/api/actions/execute", headers=self.headers, json={"task_id": task["id"]})
        self.assertEqual(r.status_code, 200, r.text)
        for _ in range(100):
            t = self.client.get(f"/api/actions/tasks/{task['id']}", headers=self.headers).json()
            if t["status"] not in ("running", "approved"):
                break
            time.sleep(0.1)
        self.assertEqual(t["status"], "completed", t)
        self.assertTrue(all(a["status"] == "completed" for a in t["actions"]))
        self.assertIn("Captured screenshot", t["actions"][1]["result"])
        # Executing twice is refused.
        r = self.client.post("/api/actions/execute", headers=self.headers, json={"task_id": task["id"]})
        self.assertEqual(r.status_code, 409)
        # Outcome is written back into the conversation.
        time.sleep(0.2)
        msgs = self.client.get(f"/api/history?conversation_id={conv}", headers=self.headers).json()["messages"]
        self.assertEqual(msgs[-1]["role"], "system")
        self.assertIn("completed successfully", msgs[-1]["content"])

    def test_emergency_stop_endpoint(self):
        r = self.client.post("/api/actions/stop", headers=self.headers)
        self.assertEqual(r.status_code, 200)
        self.assertIn("stopped", r.json())

    def test_task_history(self):
        self.chat("badplan")
        self.assertGreater(len(self.client.get("/api/actions/tasks", headers=self.headers).json()["tasks"]), 0)
        r = self.client.delete("/api/actions/tasks", headers=self.headers)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get("/api/actions/tasks", headers=self.headers).json()["tasks"], [])


class TestMemoryAndSystem(Base):
    def test_history_roundtrip_and_clear(self):
        r = self.chat("remember this message")
        cid = r.json()["conversation_id"]
        r2 = self.chat("second message", conversation_id=cid)
        self.assertEqual(r2.json()["conversation_id"], cid)
        hist = self.client.get(f"/api/history?conversation_id={cid}", headers=self.headers).json()
        self.assertEqual([m["role"] for m in hist["messages"]], ["user", "assistant", "user", "assistant"])
        self.assertEqual(self.client.delete(f"/api/history?conversation_id={cid}",
                                            headers=self.headers).json()["deleted"], 1)
        self.assertEqual(self.client.get(f"/api/history?conversation_id={cid}",
                                         headers=self.headers).status_code, 404)

    def test_settings_persist_across_restart(self):
        self.client.put("/api/settings", headers=self.headers, json={
            "settings": {"tts_rate": 1.3}, "preferences": {"user_name": "Tester"}})
        reopened = Database(Path(os.environ["FLYNN_DB_PATH"]))
        self.assertEqual(reopened.get_kv("settings")["tts_rate"], 1.3)
        self.assertEqual(reopened.get_kv("preferences")["user_name"], "Tester")
        reopened.close()

    def test_system_and_screenshot(self):
        s = self.client.get("/api/system", headers=self.headers).json()
        self.assertIn("percent", s["resources"]["cpu"])
        self.assertGreater(s["resources"]["ram"]["total_gb"], 0)
        self.assertGreater(s["screen"]["width"], 0)
        shot = self.client.get("/api/screenshot?max_width=640", headers=self.headers).json()
        self.assertEqual(shot["image_width"], 640)
        self.assertTrue(shot["image"].startswith("/9j/"))  # JPEG magic in base64

    def test_audit_log(self):
        entries = self.client.get("/api/audit", headers=self.headers).json()["entries"]
        self.assertTrue(any(e["event"] == "app_started" for e in entries))

    def test_spa_and_voice_validation(self):
        # Built frontend SPA should be served at /
        if (main.config.frontend_dist / "index.html").exists():
            home = self.client.get("/")
            self.assertEqual(home.status_code, 200)
            self.assertIn("FLYNN AI", home.text)
        # Voice transcription validates audio content-type and empty body
        bad_ct = self.client.post("/api/voice/transcribe", headers={**self.headers, "Content-Type": "text/plain"},
                                  content=b"hello")
        self.assertEqual(bad_ct.status_code, 415)
        empty = self.client.post("/api/voice/transcribe", headers={**self.headers, "Content-Type": "audio/webm"},
                                 content=b"")
        self.assertEqual(empty.status_code, 422)


if __name__ == "__main__":
    unittest.main(verbosity=2)
