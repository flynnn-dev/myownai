"""SpeechSynthesisService: Browser Web Speech, Windows SAPI WAV, and Gemini TTS."""
from __future__ import annotations

import asyncio
import base64
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from ai import gemini_sdk
from ai.provider import ProviderError
from intelligence.response_generator import sanitize_for_speech


def _windows_sapi_wav(text: str, *, rate: float = 1.0, voice: str = "") -> dict[str, Any]:
    """Synthesize speech to WAV using Windows System.Speech safely via env var (zero shell interpolation)."""
    clean = sanitize_for_speech(text)
    if not clean:
        raise ValueError("Nothing to speak.")
    # Map 0.5..2.0 multiplier to SAPI -10..10 scale.
    sapi_rate = max(-10, min(10, int(round((rate - 1.0) * 6))))
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(prefix="flynn-tts-", suffix=".wav")
        os.close(fd)
        env = {
            **os.environ,
            "FLYNN_TTS_TEXT": clean[:2500],
            "FLYNN_TTS_OUT": tmp_path,
            "FLYNN_TTS_RATE": str(sapi_rate),
            "FLYNN_TTS_VOICE": voice or "",
        }
        ps_script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$s.Rate = [int]$env:FLYNN_TTS_RATE; "
            "if ($env:FLYNN_TTS_VOICE) { try { $s.SelectVoice($env:FLYNN_TTS_VOICE) } catch {} }; "
            "$s.SetOutputToWaveFile($env:FLYNN_TTS_OUT); "
            "$s.Speak($env:FLYNN_TTS_TEXT); "
            "$s.Dispose();"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            env=env,
            capture_output=True,
            text=True,
            timeout=20,
        )
        if proc.returncode != 0 or not os.path.exists(tmp_path) or os.path.getsize(tmp_path) < 44:
            raise RuntimeError(f"Windows SAPI synthesis failed: {(proc.stderr or proc.stdout)[:200]}")
        data = Path(tmp_path).read_bytes()
        return {
            "audio_b64": base64.b64encode(data).decode("ascii"),
            "mime": "audio/wav",
            "engine": "windows_sapi",
            "voice": voice or "default",
            "text": clean,
        }
    finally:
        if tmp_path:
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except OSError:
                pass


class SpeechSynthesisService:
    async def synthesize(
        self,
        text: str,
        *,
        engine: str = "browser",
        voice: str = "",
        rate: float = 1.0,
        language: str = "en-US",
    ) -> dict[str, Any]:
        clean = sanitize_for_speech(text)
        if not clean:
            raise ValueError("Cannot synthesize empty text.")
        eng = (engine or "browser").lower().strip()
        if eng == "browser":
            return {
                "engine": "browser",
                "text": clean,
                "voice": voice,
                "rate": max(0.5, min(2.0, float(rate))),
                "language": language,
                "audio_b64": None,
                "mime": None,
            }
        if eng == "gemini_tts":
            try:
                out = await gemini_sdk.synthesize_speech(clean, voice=voice or "Kore")
                return {**out, "text": clean}
            except ProviderError as exc:
                # Honest fallback to Windows SAPI if Gemini TTS unavailable.
                try:
                    fallback = await asyncio.to_thread(_windows_sapi_wav, clean, rate=rate, voice="")
                    return {**fallback, "fallback_from": "gemini_tts", "fallback_reason": str(exc)}
                except Exception:
                    return {
                        "engine": "browser",
                        "text": clean,
                        "voice": "",
                        "rate": max(0.5, min(2.0, float(rate))),
                        "language": language,
                        "audio_b64": None,
                        "mime": None,
                        "fallback_from": "gemini_tts",
                        "fallback_reason": str(exc),
                    }
        if eng == "windows_sapi":
            return await asyncio.to_thread(_windows_sapi_wav, clean, rate=rate, voice=voice)
        raise ValueError(f"Unsupported TTS engine '{engine}'. Allowed: browser, windows_sapi, gemini_tts.")


speech_synthesis = SpeechSynthesisService()
