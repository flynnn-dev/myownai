"""VoiceSessionManager: explicit mic permission, honest transport mode, persistent session log."""
from __future__ import annotations

import json
import uuid
from typing import Any

from agent.task_manager import ws_hub
from ai import gemini_sdk
from database import db, utcnow
from memory.settings import settings_store
from voice.interruption import voice_interruption
from voice.speech_recognition import speech_recognition
from voice.vad import vad


class VoiceSessionManager:
    def __init__(self) -> None:
        self.active_session_uid: str | None = None

    async def capabilities(self) -> dict[str, Any]:
        caps = await gemini_sdk.model_capabilities()
        settings = settings_store.get_settings()
        return {
            "stt_engine": speech_recognition.active_engine(),
            "tts_engines": ["browser", "windows_sapi"] + (["gemini_tts"] if gemini_sdk.is_live_gemini_endpoint() else []),
            "gemini_transport_mode": caps.get("transport_mode", "turn_based_streaming"),
            "supports_live_bidi": bool(caps.get("supports_live_bidi")),
            "live_bidi_models": caps.get("live_bidi_models", []),
            "tts_models": caps.get("tts_models", []),
            "honest_note": (
                "Current configured model supports native bidi Live audio."
                if caps.get("supports_live_bidi")
                else "Current configured model does not support bidi Live audio; FLYNN uses turn-based streaming voice with explicit interruption."
            ),
            "vad_config": vad.client_config(
                sensitivity=float(settings.get("vad_sensitivity", 0.5)),
                noise_suppression=bool(settings.get("noise_suppression", True)),
            ),
            "privacy": {
                "explicit_mic_permission_required": True,
                "secret_recording": False,
                "raw_audio_retained": False,
            },
        }

    async def start(
        self,
        *,
        mic_permission_granted: bool,
        mode: str = "push_to_talk",
        input_device: str = "",
        output_device: str = "",
        wake_word_enabled: bool = False,
    ) -> dict[str, Any]:
        if not mic_permission_granted:
            raise PermissionError("Explicit microphone permission is required to start a voice session.")
        if mode not in ("push_to_talk", "hands_free"):
            raise ValueError("Voice mode must be 'push_to_talk' or 'hands_free'.")
        if self.active_session_uid:
            self.stop(self.active_session_uid)
        caps = await gemini_sdk.model_capabilities()
        transport_mode = "live_bidi" if caps.get("supports_live_bidi") else "turn_based_streaming"
        uid = f"vs_{uuid.uuid4().hex[:12]}"
        now = utcnow()
        db.execute(
            "INSERT INTO voice_sessions(session_uid, mode, transport_mode, status, mic_permission_granted, input_device, output_device, wake_word_enabled, started_at, metadata_json) "
            "VALUES (?, ?, ?, 'active', 1, ?, ?, ?, ?, ?)",
            (uid, mode, transport_mode, input_device[:200], output_device[:200], 1 if wake_word_enabled else 0, now, json.dumps({"model": caps.get("model")})),
        )
        self.active_session_uid = uid
        voice_interruption.register(uid)
        db.audit("voice_session_started", session_uid=uid, mode=mode, transport_mode=transport_mode)
        sess = self.get_session(uid)
        ws_hub.broadcast_sync("voice_state_changed", {"session": sess})
        return sess

    def stop(self, session_uid: str | None = None) -> dict[str, Any]:
        target = session_uid or self.active_session_uid
        if not target:
            return {"stopped": False, "detail": "No active voice session."}
        now = utcnow()
        db.execute("UPDATE voice_sessions SET status='stopped', stopped_at=? WHERE session_uid=?", (now, target))
        voice_interruption.interrupt(target, reason="session_stop")
        if self.active_session_uid == target:
            self.active_session_uid = None
        db.audit("voice_session_stopped", session_uid=target)
        sess = self.get_session(target)
        ws_hub.broadcast_sync("voice_state_changed", {"session": sess})
        return {"stopped": True, "session": sess}

    def get_session(self, session_uid: str) -> dict[str, Any]:
        row = db.query_one("SELECT * FROM voice_sessions WHERE session_uid=?", (session_uid,))
        if not row:
            return {}
        out = dict(row)
        out["mic_permission_granted"] = bool(out["mic_permission_granted"])
        out["wake_word_enabled"] = bool(out["wake_word_enabled"])
        try:
            out["metadata"] = json.loads(out.pop("metadata_json", "{}") or "{}")
        except Exception:
            out["metadata"] = {}
        return out

    def status(self) -> dict[str, Any]:
        active = self.get_session(self.active_session_uid) if self.active_session_uid else None
        recent = db.query("SELECT * FROM voice_sessions ORDER BY id DESC LIMIT 10")
        return {
            "active": bool(active and active.get("status") == "active"),
            "session": active,
            "recent": [
                {
                    **r,
                    "mic_permission_granted": bool(r["mic_permission_granted"]),
                    "wake_word_enabled": bool(r["wake_word_enabled"]),
                }
                for r in recent
            ],
            "interrupt_count": voice_interruption.interrupt_count,
        }

    def get_voice_settings(self) -> dict[str, Any]:
        s = settings_store.get_settings()
        extra = {}
        for row in db.query("SELECT key, value_json FROM voice_settings"):
            try:
                extra[row["key"]] = json.loads(row["value_json"])
            except Exception:
                extra[row["key"]] = row["value_json"]
        return {
            "voice_mode": s.get("voice_mode", "push_to_talk"),
            "tts_enabled": s.get("tts_enabled", True),
            "tts_voice": s.get("tts_voice", ""),
            "tts_rate": s.get("tts_rate", 1.0),
            "tts_pitch": s.get("tts_pitch", 1.0),
            "tts_engine": extra.get("tts_engine", "browser"),
            "voice_language": s.get("voice_language", "en-US"),
            "voice_auto_send": s.get("voice_auto_send", True),
            "wake_word_enabled": s.get("wake_word_enabled", False),
            "wake_word": s.get("wake_word", "hey flynn"),
            "voice_input_device": s.get("voice_input_device", ""),
            "voice_output_device": s.get("voice_output_device", ""),
            "vad_sensitivity": s.get("vad_sensitivity", 0.5),
            "noise_suppression": s.get("noise_suppression", True),
        }

    def update_voice_settings(self, updates: dict[str, Any]) -> dict[str, Any]:
        from memory.settings import SettingsUpdate

        allowed_global = {
            "voice_mode", "tts_enabled", "tts_voice", "tts_rate", "tts_pitch", "voice_language",
            "voice_auto_send", "wake_word_enabled", "wake_word", "voice_input_device",
            "voice_output_device", "vad_sensitivity", "noise_suppression",
        }
        g_upd = {k: v for k, v in updates.items() if k in allowed_global and v is not None}
        if g_upd:
            settings_store.update_settings(SettingsUpdate(**g_upd))
        if updates.get("tts_engine") in ("browser", "windows_sapi", "gemini_tts"):
            db.execute(
                "INSERT INTO voice_settings(key, value_json, updated_at) VALUES ('tts_engine', ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at",
                (json.dumps(updates["tts_engine"]), utcnow()),
            )
        return self.get_voice_settings()


voice_session_manager = VoiceSessionManager()
