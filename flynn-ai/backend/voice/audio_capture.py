"""AudioCaptureService: validates uploaded audio payloads without retaining raw recordings."""
from __future__ import annotations

from typing import Any

from voice.vad import vad

MAX_AUDIO_BYTES = 25 * 1024 * 1024
ALLOWED_AUDIO_MIMES = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/mp4": "m4a",
    "audio/x-m4a": "m4a",
    "audio/flac": "flac",
    "audio/aac": "aac",
}


class AudioCaptureService:
    def validate_and_inspect(
        self,
        audio: bytes,
        content_type: str,
        *,
        sensitivity: float = 0.5,
    ) -> dict[str, Any]:
        mime = (content_type or "audio/webm").split(";")[0].strip().lower()
        if not mime.startswith("audio/"):
            raise ValueError("Expected an audio/* request body.")
        if not audio:
            raise ValueError("Empty audio.")
        if len(audio) > MAX_AUDIO_BYTES:
            raise OverflowError("Audio is larger than 25 MB.")
        ext = ALLOWED_AUDIO_MIMES.get(mime, "webm")
        vad_info = vad.analyze_wav(audio, sensitivity=sensitivity) if ext == "wav" else {"supported": False, "speech_detected": True}
        return {
            "mime_type": mime,
            "ext": ext,
            "size_bytes": len(audio),
            "vad": vad_info,
            "retained": False,  # FLYNN never stores raw recordings by default
        }


audio_capture_service = AudioCaptureService()
