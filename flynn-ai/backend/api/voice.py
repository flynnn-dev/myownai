"""Stage 6 Voice System API endpoints (preserves raw-body POST /api/voice/transcribe)."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ai.provider import ProviderError
from memory.settings import settings_store
from voice.audio_capture import audio_capture_service
from voice.interruption import voice_interruption
from voice.session_manager import voice_session_manager
from voice.speech_recognition import speech_recognition
from voice.speech_synthesis import speech_synthesis
from voice.wake_word import wake_word_service

router = APIRouter(prefix="/api/voice", tags=["voice"])


class StartVoiceSessionReq(BaseModel):
    mic_permission_granted: bool = False
    mode: Literal["push_to_talk", "hands_free"] = "push_to_talk"
    input_device: str = Field(default="", max_length=200)
    output_device: str = Field(default="", max_length=200)
    wake_word_enabled: bool = False


class StopVoiceSessionReq(BaseModel):
    session_uid: str | None = None


class SpeakReq(BaseModel):
    text: str = Field(min_length=1, max_length=2500)
    engine: Literal["browser", "windows_sapi", "gemini_tts"] | None = None
    voice: str = Field(default="", max_length=120)
    rate: float | None = Field(default=None, ge=0.5, le=2.0)
    language: str | None = None


class InterruptReq(BaseModel):
    session_uid: str | None = None
    reason: str = Field(default="user", max_length=80)


class VoiceSettingsUpdateReq(BaseModel):
    voice_mode: Literal["push_to_talk", "hands_free"] | None = None
    tts_enabled: bool | None = None
    tts_voice: str | None = Field(default=None, max_length=200)
    tts_rate: float | None = Field(default=None, ge=0.5, le=2.0)
    tts_pitch: float | None = Field(default=None, ge=0.0, le=2.0)
    tts_engine: Literal["browser", "windows_sapi", "gemini_tts"] | None = None
    voice_language: str | None = None
    voice_auto_send: bool | None = None
    wake_word_enabled: bool | None = None
    wake_word: str | None = Field(default=None, max_length=60)
    voice_input_device: str | None = Field(default=None, max_length=200)
    voice_output_device: str | None = Field(default=None, max_length=200)
    vad_sensitivity: float | None = Field(default=None, ge=0.05, le=1.0)
    noise_suppression: bool | None = None


class WakeCheckReq(BaseModel):
    transcript: str = Field(max_length=1000)


@router.get("/capabilities")
async def voice_capabilities():
    return await voice_session_manager.capabilities()


@router.get("/session/status")
async def voice_session_status():
    return voice_session_manager.status()


@router.post("/session/start")
async def voice_session_start(req: StartVoiceSessionReq):
    try:
        sess = await voice_session_manager.start(
            mic_permission_granted=req.mic_permission_granted,
            mode=req.mode,
            input_device=req.input_device,
            output_device=req.output_device,
            wake_word_enabled=req.wake_word_enabled,
        )
        return {"session": sess}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/session/stop")
async def voice_session_stop(req: StopVoiceSessionReq | None = None):
    return voice_session_manager.stop(req.session_uid if req else None)


@router.post("/transcribe")
async def transcribe(request: Request, language: str | None = None):
    """Speech-to-text accepting either raw audio/* body OR multipart/form-data file upload."""
    ct_header = request.headers.get("content-type", "audio/webm")
    if "multipart/form-data" in ct_header.lower():
        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            raise HTTPException(status_code=422, detail="Multipart upload must contain a 'file' field.")
        audio = await upload.read()
        content_type = getattr(upload, "content_type", None) or "audio/webm"
        filename = getattr(upload, "filename", None) or "speech.webm"
        if not language and form.get("language"):
            language = str(form.get("language"))
    else:
        content_type = ct_header.split(";")[0]
        audio = await request.body()
        filename = "speech.webm"

    s = settings_store.get_settings()
    try:
        info = audio_capture_service.validate_and_inspect(
            audio,
            content_type,
            sensitivity=float(s.get("vad_sensitivity", 0.5)),
        )
    except OverflowError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        msg = str(exc)
        status = 415 if "audio/*" in msg else 422
        raise HTTPException(status_code=status, detail=msg) from exc

    if filename == "speech.webm":
        filename = f"speech.{info['ext']}"

    try:
        out = await speech_recognition.transcribe(
            audio, filename=filename, mime_type=info["mime_type"], language=language
        )
    except ProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    wake = wake_word_service.check(
        out["text"],
        wake_word=str(s.get("wake_word", "hey flynn")),
        enabled=bool(s.get("wake_word_enabled", False)),
    )
    return {**out, "vad": info["vad"], "wake": wake, "retained": False}


@router.post("/speak")
async def voice_speak(req: SpeakReq):
    vs = voice_session_manager.get_voice_settings()
    engine = req.engine or vs.get("tts_engine", "browser")
    rate = req.rate if req.rate is not None else float(vs.get("tts_rate", 1.0))
    voice = req.voice or str(vs.get("tts_voice", ""))
    language = req.language or str(vs.get("voice_language", "en-US"))
    try:
        return await speech_synthesis.synthesize(req.text, engine=engine, voice=voice, rate=rate, language=language)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Speech synthesis failed: {exc}") from exc


@router.post("/interrupt")
async def voice_interrupt(req: InterruptReq | None = None):
    return voice_interruption.interrupt(
        req.session_uid if req else None,
        reason=req.reason if req else "user",
    )


@router.post("/wake-check")
async def voice_wake_check(req: WakeCheckReq):
    s = settings_store.get_settings()
    return wake_word_service.check(
        req.transcript,
        wake_word=str(s.get("wake_word", "hey flynn")),
        enabled=bool(s.get("wake_word_enabled", False)),
    )


@router.get("/settings")
async def get_voice_settings():
    return {"settings": voice_session_manager.get_voice_settings()}


@router.put("/settings")
async def put_voice_settings(req: VoiceSettingsUpdateReq):
    data: dict[str, Any] = req.model_dump(exclude_none=True)
    return {"settings": voice_session_manager.update_voice_settings(data)}
