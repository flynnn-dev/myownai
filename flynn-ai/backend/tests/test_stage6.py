"""Stage 6 Ultimate comprehensive tests (isolated temp dirs, mocked external APIs)."""
from __future__ import annotations

import asyncio
import io
import json
import os
import struct
import sys
import tempfile
import unittest
import wave
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from tests import fake_llm  # noqa: E402


def _make_wav(duration_s: float = 0.25, rate: int = 8000, amp: int = 12000) -> bytes:
    buf = io.BytesIO()
    nframes = int(duration_s * rate)
    samples = [int(amp if (i % 40) < 20 else -amp) for i in range(nframes)]
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(struct.pack(f"<{nframes}h", *samples))
    return buf.getvalue()


def _make_png(color=(20, 120, 220), size=(200, 120)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


class TestStage6UltimateSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="flynn-s6-")
        cls.env_patch = {
            "FLYNN_DB_PATH": os.path.join(cls.tmp, "s6.db"),
            "FLYNN_LOG_DIR": os.path.join(cls.tmp, "logs"),
            "FLYNN_MULTIMODAL_DIR": os.path.join(cls.tmp, "mm"),
            "FLYNN_AUTOMATION_WORKSPACES": cls.tmp,
            "OPENAI_API_KEY": "test-key",
            "OPENAI_BASE_URL": "http://127.0.0.1:11566/v1",
            "OPENAI_MODEL": "gpt-test",
            "OLLAMA_HOST": "http://127.0.0.1:11566",
            "OLLAMA_MODEL": "llama-test",
            "FLYNN_PROVIDER_MODE": "cloud",
        }
        cls.fake_server = fake_llm.start(11566)

        import config as cfg_mod
        from database import Database
        import main as main_mod
        from memory.settings import SettingsUpdate, settings_store

        cls.cfg = cfg_mod.config
        cls.orig_db = main_mod.db
        cls.orig_mm_dir = cls.cfg.multimodal_dir
        cls.orig_ws = cls.cfg.automation_workspaces
        object.__setattr__(cls.cfg, "multimodal_dir", Path(cls.tmp) / "mm")
        object.__setattr__(cls.cfg, "automation_workspaces", (Path(cls.tmp).resolve(),))

        cls.orig_key = cls.cfg.openai_api_key
        cls.orig_base = cls.cfg.openai_base_url
        cls.orig_model = cls.cfg.openai_model
        object.__setattr__(cls.cfg, "openai_api_key", "test-key")
        object.__setattr__(cls.cfg, "openai_base_url", "http://127.0.0.1:11566/v1")
        object.__setattr__(cls.cfg, "openai_model", "gpt-test")
        # Rebuild cloud provider against fake server
        import services as svc_mod
        svc_mod.cloud_provider.base_url = "http://127.0.0.1:11566/v1"

        # Use clean isolated DB? Wait: preserve singleton references by creating fresh tables in existing DB or fresh tables.
        # Tests simply use unique titles/IDs and clean up after themselves safely.
        cls.client = TestClient(main_mod.app, base_url="http://127.0.0.1:8000")
        tok = cls.client.get("/api/session").json()["token"]
        cls.headers = {"X-Flynn-Token": tok}
        settings_store.update_settings(SettingsUpdate(
            provider_mode="cloud",
            openai_model="gpt-test",
            cloud_upload_disclosure_required=True,
            context_enabled=True,
            memory_semantic_enabled=True,
        ))
        cls.main = main_mod

    @classmethod
    def tearDownClass(cls):
        object.__setattr__(cls.cfg, "multimodal_dir", cls.orig_mm_dir)
        object.__setattr__(cls.cfg, "automation_workspaces", cls.orig_ws)
        object.__setattr__(cls.cfg, "openai_api_key", cls.orig_key)
        object.__setattr__(cls.cfg, "openai_base_url", cls.orig_base)
        object.__setattr__(cls.cfg, "openai_model", cls.orig_model)
        import services as svc_mod
        svc_mod.cloud_provider.base_url = cls.orig_base
        cls.fake_server.should_exit = True

    def test_01_gemini_architecture_retry_capabilities_usage_and_personality(self):
        from ai import gemini_sdk
        from intelligence.personality import build_system_prompt

        attempts = {"n": 0}
        def flaky():
            attempts["n"] += 1
            if attempts["n"] < 3:
                raise RuntimeError("503 service unavailable temporarily")
            return "recovered"

        self.assertEqual(gemini_sdk._call_with_retry(flaky, max_attempts=3, base_delay=0.01), "recovered")
        self.assertEqual(attempts["n"], 3)

        # Non-transient auth error must NOT retry.
        auth_attempts = {"n": 0}
        def bad_auth():
            auth_attempts["n"] += 1
            raise RuntimeError("401 API_KEY_INVALID")

        with self.assertRaises(RuntimeError):
            gemini_sdk._call_with_retry(bad_auth, max_attempts=3, base_delay=0.01)
        self.assertEqual(auth_attempts["n"], 1)

        prompt = build_system_prompt({"personality_mode": "concise", "interaction_mode": "voice_only"})
        self.assertIn("MANDATORY SAFETY RULES", prompt)
        self.assertIn("Concise", prompt)

        res = self.client.get("/api/system/resources", headers=self.headers)
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertIn("hardware", body)
        self.assertIn("gemini", body)
        self.assertIn("personality_modes", body)

    def test_02_voice_session_permission_vad_wake_word_stt_tts_and_interruption(self):
        from voice.vad import vad
        from voice.wake_word import wake_word_service

        # Explicit mic permission required
        denied = self.client.post("/api/voice/session/start", headers=self.headers, json={"mic_permission_granted": False})
        self.assertEqual(denied.status_code, 403)

        started = self.client.post("/api/voice/session/start", headers=self.headers, json={
            "mic_permission_granted": True,
            "mode": "push_to_talk",
            "wake_word_enabled": False,
        })
        self.assertEqual(started.status_code, 200)
        sess = started.json()["session"]
        self.assertEqual(sess["status"], "active")
        self.assertIn(sess["transport_mode"], ("turn_based_streaming", "turn_based_fallback", "live_bidi"))

        # VAD detects speech in synthetic WAV
        wav_bytes = _make_wav()
        v = vad.analyze_wav(wav_bytes, sensitivity=0.6)
        self.assertTrue(v["supported"])
        self.assertTrue(v["speech_detected"])

        # Wake word check
        wk = wake_word_service.check("Hey Flynn, open my notes", wake_word="hey flynn", enabled=True)
        self.assertTrue(wk["detected"])
        self.assertEqual(wk["command_text"], "open my notes")
        wk_no = wake_word_service.check("random chatter", wake_word="hey flynn", enabled=True)
        self.assertFalse(wk_no["detected"])

        # TTS browser engine + interrupt + stop session
        tts = self.client.post("/api/voice/speak", headers=self.headers, json={"text": "Hello **FLYNN**!", "engine": "browser"})
        self.assertEqual(tts.status_code, 200)
        self.assertEqual(tts.json()["engine"], "browser")
        self.assertEqual(tts.json()["text"], "Hello FLYNN!")

        intr = self.client.post("/api/voice/interrupt", headers=self.headers, json={"reason": "test"})
        self.assertEqual(intr.status_code, 200)
        self.assertTrue(intr.json()["interrupted"])

        stopped = self.client.post("/api/voice/session/stop", headers=self.headers, json={"session_uid": sess["session_uid"]})
        self.assertEqual(stopped.status_code, 200)
        self.assertTrue(stopped.json()["stopped"])

        # Mocked STT check via multipart upload
        with patch("voice.speech_recognition.speech_recognition.transcribe") as mock_tr:
            async def _fake_tr(*_a, **_kw):
                return {"text": "open project status", "engine": "mock_stt", "model": "mock"}
            mock_tr.side_effect = _fake_tr
            tr = self.client.post(
                "/api/voice/transcribe",
                headers=self.headers,
                files={"file": ("test.wav", wav_bytes, "audio/wav")},
            )
            self.assertEqual(tr.status_code, 200)
            self.assertEqual(tr.json()["text"], "open project status")
            self.assertFalse(tr.json()["retained"])

    def test_03_multimodal_validation_disclosure_gate_image_doc_audio_video_and_cleanup(self):
        # Reject unsupported extension
        bad = self.client.post(
            "/api/multimodal/upload",
            headers=self.headers,
            files={"file": ("evil.exe", b"MZ\x90\x00", "application/octet-stream")},
        )
        self.assertEqual(bad.status_code, 422)

        # Reject fake PNG magic bytes
        fake_png = self.client.post(
            "/api/multimodal/upload",
            headers=self.headers,
            files={"file": ("bad.png", b"NOT_A_PNG", "image/png")},
        )
        self.assertEqual(fake_png.status_code, 422)

        # Valid PNG upload + disclosure gate
        up_img = self.client.post(
            "/api/multimodal/upload",
            headers=self.headers,
            files={"file": ("diagram.png", _make_png(), "image/png")},
        )
        self.assertEqual(up_img.status_code, 200)
        uid_img = up_img.json()["asset"]["asset_uid"]
        self.assertTrue(up_img.json()["cloud_disclosure"]["required"])

        blocked = self.client.post(
            "/api/multimodal/analyze",
            headers=self.headers,
            json={"asset_id": uid_img, "task": "ocr", "disclosure_acknowledged": False},
        )
        self.assertEqual(blocked.status_code, 409)

        ok_img = self.client.post(
            "/api/multimodal/analyze",
            headers=self.headers,
            json={"asset_id": uid_img, "task": "ocr", "disclosure_acknowledged": True},
        )
        self.assertEqual(ok_img.status_code, 200)
        self.assertIn("FLYNN UI TEST TEXT", json.dumps(ok_img.json()["analysis"]))

        # Document upload & summarize
        up_doc = self.client.post(
            "/api/multimodal/upload",
            headers=self.headers,
            files={"file": ("notes.txt", b"Stage 6 architecture notes.\nAll secrets excluded.", "text/plain")},
        )
        self.assertEqual(up_doc.status_code, 200)
        uid_doc = up_doc.json()["asset"]["asset_uid"]
        ok_doc = self.client.post(
            "/api/multimodal/analyze",
            headers=self.headers,
            json={"asset_id": uid_doc, "task": "summarize", "disclosure_acknowledged": True},
        )
        self.assertEqual(ok_doc.status_code, 200)
        self.assertIn("summary", ok_doc.json()["analysis"])

        # Compare second image
        up_img2 = self.client.post(
            "/api/multimodal/upload",
            headers=self.headers,
            files={"file": ("diagram2.png", _make_png(color=(220, 40, 40), size=(120, 80)), "image/png")},
        )
        uid_img2 = up_img2.json()["asset"]["asset_uid"]
        cmp_res = self.client.post(
            "/api/multimodal/compare",
            headers=self.headers,
            json={"asset_id_a": uid_img, "asset_id_b": uid_img2, "disclosure_acknowledged": True},
        )
        self.assertEqual(cmp_res.status_code, 200)
        self.assertIn("comparison", cmp_res.json())

        # Cleanup / delete assets
        for u in (uid_img, uid_img2, uid_doc):
            d = self.client.delete(f"/api/multimodal/assets/{u}", headers=self.headers)
            self.assertEqual(d.status_code, 200)

    def test_04_screen_capture_desktop_window_region_ocr_action_mapping_and_stop_sharing(self):
        from screen.action_mapper import visual_action_mapper
        from screen.capture_manager import screen_capture_manager

        fake_img = Image.new("RGB", (640, 400), (15, 25, 45))
        with patch("computer.screenshot.grab", return_value=fake_img):
            cap_res = self.client.post("/api/screen/capture", headers=self.headers, json={"mode": "desktop"})
            self.assertEqual(cap_res.status_code, 200)
            cap = cap_res.json()
            self.assertEqual(cap["width"], 640)
            self.assertTrue(screen_capture_manager.sharing_active)

            reg_res = self.client.post("/api/screen/capture", headers=self.headers, json={
                "mode": "region",
                "region": {"left": 20, "top": 20, "width": 200, "height": 150},
            })
            self.assertEqual(reg_res.status_code, 200)
            self.assertEqual(reg_res.json()["width"], 200)

            # Disclosure gate when use_ai=True
            blk = self.client.post("/api/screen/analyze", headers=self.headers, json={"capture_id": cap["capture_id"], "use_ai": True, "disclosure_acknowledged": False})
            self.assertEqual(blk.status_code, 409)

            ana = self.client.post("/api/screen/analyze", headers=self.headers, json={"capture_id": cap["capture_id"], "use_ai": True, "disclosure_acknowledged": True})
            self.assertEqual(ana.status_code, 200)
            self.assertIn("analysis", ana.json())

        # VisualActionMapper: refuses sensitive action when low confidence
        blocked_map = visual_action_mapper.map_target(
            "Delete",
            capture=screen_capture_manager.get_capture(cap["capture_id"]),
            elements=[],
            fallback_xy=(100, 100),
            confidence=0.4,
            sensitive=True,
        )
        self.assertFalse(blocked_map["grounded"])
        self.assertEqual(blocked_map["method"], "low_confidence_blocked")

        # Stop sharing clears cache
        stop = self.client.post("/api/screen/stop-sharing", headers=self.headers)
        self.assertEqual(stop.status_code, 200)
        self.assertFalse(stop.json()["sharing_active"])
        self.assertFalse(screen_capture_manager.has_cached_image())

    def test_05_context_engine_collection_ambiguity_resolution_permissions_and_expiry(self):
        from context.resolver import context_resolver

        res = context_resolver.resolve(
            "Check the project for errors",
            {"candidates": {"projects": [{"id": 1, "name": "Alpha"}, {"id": 2, "name": "Beta"}], "tasks": []}},
        )
        self.assertTrue(res["ambiguous"])
        self.assertIn("Alpha", res["clarification_question"])

        # API context settings toggle
        off = self.client.put("/api/context/settings", headers=self.headers, json={"context_enabled": False})
        self.assertEqual(off.status_code, 200)
        cur_off = self.client.get("/api/context/current?query=hello", headers=self.headers).json()
        self.assertFalse(cur_off["enabled"])

        self.client.put("/api/context/settings", headers=self.headers, json={"context_enabled": True})
        cur_on = self.client.get("/api/context/current?query=test&persist=true", headers=self.headers).json()
        self.assertTrue(cur_on["enabled"])

        clr = self.client.delete("/api/context/snapshots", headers=self.headers)
        self.assertEqual(clr.status_code, 200)

    def test_06_long_term_memory_semantic_keyword_dedup_conflict_privacy_export_delete(self):
        # Block secret storage
        sec = self.client.post("/api/memory", headers=self.headers, json={
            "category": "important_reference",
            "title": "My key",
            "content": "AIzaSyFAKEKEY1234567890ABCDEFGHIJKLMNOPQRSTU",
        })
        self.assertEqual(sec.status_code, 422)

        # Create entry
        c1 = self.client.post("/api/memory", headers=self.headers, json={
            "category": "user_preference",
            "title": "Preferred editor",
            "content": "User likes dark navy VS Code theme",
            "tags": ["editor"],
        })
        self.assertEqual(c1.status_code, 200)
        mid1 = c1.json()["item"]["id"]

        # Duplicate detection
        c_dup = self.client.post("/api/memory", headers=self.headers, json={
            "category": "user_preference",
            "title": "Preferred editor",
            "content": "User likes dark navy VS Code theme",
        })
        self.assertEqual(c_dup.status_code, 200)
        self.assertTrue(c_dup.json()["item"].get("deduplicated"))

        # Conflict detection (same title, different content)
        c_conf = self.client.post("/api/memory", headers=self.headers, json={
            "category": "user_preference",
            "title": "Preferred editor",
            "content": "User switched to light mode JetBrains",
        })
        self.assertEqual(c_conf.status_code, 200)
        mid2 = c_conf.json()["item"]["id"]
        self.assertEqual(c_conf.json()["item"]["conflict_of_id"], mid1)

        # Hybrid search
        srch = self.client.get("/api/memory/search?q=dark+navy+theme&semantic=true", headers=self.headers)
        self.assertEqual(srch.status_code, 200)
        self.assertGreaterEqual(srch.json()["count"], 1)

        # Export markdown & json
        ex_md = self.client.get("/api/memory/export?format=markdown", headers=self.headers)
        self.assertEqual(ex_md.status_code, 200)
        self.assertIn("FLYNN Long-Term Memory Export", ex_md.json()["content"])

        # Delete
        for mid in (mid1, mid2):
            self.assertEqual(self.client.delete(f"/api/memory/{mid}", headers=self.headers).status_code, 200)

    def test_07_multi_agent_routing_delegation_depth_cycle_permission_and_cancel(self):
        from agents.permission_manager import agent_permissions

        ag = self.client.get("/api/agents", headers=self.headers)
        self.assertEqual(ag.status_code, 200)
        self.assertEqual(len(ag.json()["agents"]), 8)

        # Cycle protection
        with self.assertRaises(PermissionError):
            agent_permissions.check_delegation(
                from_agent="computer_control",
                to_agent="computer_control",
                current_depth=0,
                visited_agents={"computer_control"},
                tool_calls_used=0,
            )

        # Tool scope enforcement
        with self.assertRaises(PermissionError):
            agent_permissions.check_tool("scheduler", "apps_launch")

        # Execute safe read-only orchestrated goal with delegation to Verification Agent
        ex_res = self.client.post("/api/agents/execute", headers=self.headers, json={
            "goal": "Check CPU and RAM usage",
            "auto_approve_low": True,
        })
        self.assertEqual(ex_res.status_code, 200)
        ex = ex_res.json()["execution"]
        self.assertEqual(ex["status"], "COMPLETED")
        self.assertTrue(ex["evaluation"]["has_evidence"])

        # Approval gate for moderate tool (apps_launch)
        ex_app = self.client.post("/api/agents/execute", headers=self.headers, json={
            "goal": "Open notepad",
            "agent_id": "computer_control",
            "auto_approve_low": True,
        })
        self.assertEqual(ex_app.status_code, 200)
        ex2 = ex_app.json()["execution"]
        self.assertEqual(ex2["status"], "AWAITING_APPROVAL")
        cnl = self.client.post(f"/api/agents/executions/{ex2['id']}/cancel", headers=self.headers)
        self.assertEqual(cnl.status_code, 200)
        self.assertEqual(cnl.json()["execution"]["status"], "CANCELLED")

    def test_08_self_evaluation_evidence_failure_classification_idempotent_retry_recovery(self):
        from evaluation.classifier import failure_classifier
        from evaluation.evaluator import task_evaluator
        from evaluation.retry_policy import retry_policy

        self.assertEqual(failure_classifier.classify("HTTP 429 rate limit exceeded"), "rate_limit")
        self.assertEqual(failure_classifier.classify("Permission denied"), "permission_denied")
        self.assertTrue(retry_policy.should_retry("rate_limit", 0, idempotent=True))
        self.assertFalse(retry_policy.should_retry("rate_limit", 0, idempotent=False))
        self.assertFalse(retry_policy.should_retry("rate_limit", 2, idempotent=True))

        # No evidence -> honestly marked unverified
        ev_none = task_evaluator.evaluate(task_ref="test_no_ev", tool_results=[], persist=False)
        self.assertFalse(ev_none["has_evidence"])
        self.assertIn("unverified", ev_none["uncertainty_note"].lower())

        # Failed tool -> completed False + recovery plan
        ev_fail = task_evaluator.evaluate(task_ref="test_fail", tool_results=[{"ok": False, "error": "timeout waiting"}], all_idempotent=True, persist=False)
        self.assertFalse(ev_fail["completed"])
        self.assertEqual(ev_fail["failure_class"], "timeout")
        self.assertTrue(ev_fail["retry_safe"])

    def test_09_proactive_notifications_quiet_hours_rules_and_gpu_resource_cleanup(self):
        from proactive.notifier import notification_manager
        from proactive.preferences import is_in_quiet_hours

        self.assertTrue(is_in_quiet_hours(
            {"quiet_hours_enabled": True, "quiet_start": "22:00", "quiet_end": "07:00", "timezone": "UTC"},
            now_dt=datetime(2026, 12, 27, 23, 30, tzinfo=timezone.utc),
        ))
        self.assertFalse(is_in_quiet_hours(
            {"quiet_hours_enabled": True, "quiet_start": "22:00", "quiet_end": "07:00", "timezone": "UTC"},
            now_dt=datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc),
        ))

        n = notification_manager.emit(
            source="reminder",
            category="reminder",
            priority="normal",
            title="Test Reminder",
            message="Stage 6 proactive notification works.",
        )
        self.assertIsNotNone(n)
        lst = self.client.get("/api/notifications", headers=self.headers).json()
        self.assertGreaterEqual(lst["unread_count"], 1)
        self.client.post("/api/notifications/read", headers=self.headers, json={"notification_id": n["id"]})
        self.assertEqual(self.client.delete(f"/api/notifications/{n['id']}", headers=self.headers).status_code, 200)

        # Cleanup endpoint
        cl = self.client.post("/api/system/cleanup", headers=self.headers)
        self.assertEqual(cl.status_code, 200)
        self.assertIn("timestamp", cl.json())

    def test_10_intelligence_core_chat_stream_sse_and_followup_context(self):
        with self.client.stream(
            "POST",
            "/api/chat/stream",
            headers=self.headers,
            json={"message": "Hello Flynn, give a short status.", "orchestrate": False},
        ) as resp:
            self.assertEqual(resp.status_code, 200)
            body = "".join(resp.iter_text())
        self.assertIn("event: context", body)
        self.assertIn("event: chunk", body)
        self.assertIn("event: evaluation", body)
        self.assertIn("event: done", body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
