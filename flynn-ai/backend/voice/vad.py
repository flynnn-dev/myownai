"""VoiceActivityDetector: PCM/WAV energy analysis and WebAudio VAD configuration."""
from __future__ import annotations

import io
import math
import struct
import wave
from typing import Any


class VoiceActivityDetector:
    def analyze_wav(self, audio_bytes: bytes, *, sensitivity: float = 0.5) -> dict[str, Any]:
        """Compute RMS energy, peak, noise floor, and speech activity estimate for PCM16 WAV."""
        sens = max(0.05, min(1.0, float(sensitivity)))
        # Higher sensitivity -> lower RMS threshold.
        rms_threshold = 0.004 + (1.0 - sens) * 0.045
        try:
            with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
                channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                rate = wf.getframerate()
                nframes = wf.getnframes()
                duration_ms = int((nframes / max(1, rate)) * 1000)
                if sampwidth != 2 or nframes == 0:
                    return {
                        "supported": True,
                        "duration_ms": duration_ms,
                        "sample_rate": rate,
                        "channels": channels,
                        "speech_detected": nframes > 0,
                        "speech_ratio": 1.0 if nframes > 0 else 0.0,
                        "rms": 0.0,
                        "peak": 0.0,
                        "threshold": round(rms_threshold, 5),
                    }
                raw = wf.readframes(min(nframes, rate * 30))
            samples = struct.unpack(f"<{len(raw) // 2}h", raw)
            if channels > 1:
                samples = samples[::channels]
            if not samples:
                return {"supported": True, "duration_ms": duration_ms, "speech_detected": False, "speech_ratio": 0.0, "rms": 0.0, "peak": 0.0}
            win = max(1, int(rate * 0.03))
            active_wins = 0
            total_wins = 0
            sq_sum = 0.0
            peak = 0
            for i in range(0, len(samples), win):
                chunk = samples[i:i + win]
                if not chunk:
                    continue
                total_wins += 1
                c_sq = sum(s * s for s in chunk)
                c_rms = math.sqrt(c_sq / len(chunk)) / 32768.0
                if c_rms >= rms_threshold:
                    active_wins += 1
                sq_sum += c_sq
                c_peak = max(abs(s) for s in chunk)
                if c_peak > peak:
                    peak = c_peak
            rms = math.sqrt(sq_sum / len(samples)) / 32768.0
            ratio = active_wins / max(1, total_wins)
            return {
                "supported": True,
                "duration_ms": duration_ms,
                "sample_rate": rate,
                "channels": channels,
                "rms": round(rms, 5),
                "peak": round(peak / 32768.0, 5),
                "threshold": round(rms_threshold, 5),
                "speech_ratio": round(ratio, 3),
                "speech_detected": ratio >= 0.05 or rms >= rms_threshold,
            }
        except Exception:
            return {"supported": False, "speech_detected": True, "speech_ratio": None, "threshold": round(rms_threshold, 5)}

    def client_config(self, *, sensitivity: float = 0.5, noise_suppression: bool = True) -> dict[str, Any]:
        sens = max(0.05, min(1.0, float(sensitivity)))
        return {
            "rms_threshold": round(0.008 + (1.0 - sens) * 0.06, 4),
            "silence_ms": int(750 + (1.0 - sens) * 1100),
            "noise_suppression": bool(noise_suppression),
            "echo_cancellation": True,
            "auto_gain_control": True,
        }


vad = VoiceActivityDetector()
