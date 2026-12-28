"""SpeechRecognitionService: Gemini multimodal audio STT or OpenAI Whisper fallback."""
from __future__ import annotations

from typing import Any

from ai import gemini_sdk
from ai.provider import ProviderError
from config import config


class SpeechRecognitionService:
    def active_engine(self) -> str:
        if config.cloud_provider_kind == "gemini" and gemini_sdk.is_live_gemini_endpoint():
            return "gemini_multimodal_audio"
        if config.openai_api_key:
            return "openai_whisper"
        return "browser_only"

    async def transcribe(
        self,
        audio: bytes,
        *,
        filename: str = "speech.webm",
        mime_type: str = "audio/webm",
        language: str | None = None,
    ) -> dict[str, Any]:
        from services import cloud_provider

        if config.cloud_provider_kind == "gemini" and gemini_sdk.is_live_gemini_endpoint():
            text = await gemini_sdk.transcribe_audio(audio, mime_type=mime_type, language=language)
            return {"text": text.strip(), "engine": "gemini_multimodal_audio", "model": config.gemini_model}
        if config.openai_api_key:
            text = await cloud_provider.transcribe(audio, filename, mime_type, language)
            return {"text": text.strip(), "engine": "openai_whisper", "model": config.openai_transcribe_model}
        raise ProviderError(
            "Server-side transcription requires GEMINI_API_KEY (multimodal audio) or OPENAI_API_KEY (Whisper) in .env. "
            "Browser SpeechRecognition remains available in Chrome/Edge."
        )


speech_recognition = SpeechRecognitionService()
