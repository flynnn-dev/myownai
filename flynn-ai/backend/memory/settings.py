"""Assistant settings and user preferences (persisted in SQLite).

API keys are deliberately NOT settings: they live only in environment variables.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from config import config
from database import db

DEFAULT_SETTINGS: dict[str, Any] = {
    "provider_mode": config.provider_mode,
    "openai_model": config.cloud_default_model,
    "ollama_model": config.ollama_model,
    "temperature": 0.4,
    "history_context_messages": 20,
    "tts_enabled": True,
    "tts_voice": "",
    "tts_rate": 1.0,
    "tts_pitch": 1.0,
    "voice_language": "en-US",
    "voice_auto_send": True,
    "screenshot_auto_refresh": 0,
    "attach_screenshot": False,
    # Stage 2 additions
    "agent_max_steps": config.agent_max_steps,
    "agent_max_retries": config.agent_max_retries,
    "browser_headless": config.browser_headless,
    "browser_allowed_domains": list(config.browser_allowed_domains),
    # Stage 3 additions
    "browser_persistent_profile": False,
    "search_provider": config.search_provider,
    # Stage 5 additions
    "clipboard_enabled": config.clipboard_monitoring_enabled,
    # Stage 6 Ultimate additions
    "personality_mode": "normal",
    "interaction_mode": "combined",
    "response_length": "balanced",
    "assistant_greeting": "Hello, I'm FLYNN. How can I help?",
    "voice_mode": "push_to_talk",
    "wake_word_enabled": False,
    "wake_word": "hey flynn",
    "voice_input_device": "",
    "voice_output_device": "",
    "vad_sensitivity": 0.5,
    "noise_suppression": True,
    "context_enabled": True,
    "context_ttl_minutes": 60,
    "context_share_active_app": True,
    "context_share_browser": True,
    "context_share_project": True,
    "memory_auto_extract": True,
    "memory_semantic_enabled": True,
    "cloud_upload_disclosure_required": True,
    "proactive_enabled": True,
}

DEFAULT_PREFERENCES: dict[str, Any] = {
    "user_name": "",
    "custom_instructions": "",
    "default_save_dir": "Desktop",
}

_MODEL_RE = r"^[A-Za-z0-9._:/\-]{1,100}$"


class SettingsUpdate(BaseModel):
    provider_mode: Literal["cloud", "local", "hybrid"] | None = None
    openai_model: str | None = Field(default=None, pattern=_MODEL_RE)
    ollama_model: str | None = Field(default=None, pattern=_MODEL_RE)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    history_context_messages: int | None = Field(default=None, ge=0, le=100)
    tts_enabled: bool | None = None
    tts_voice: str | None = Field(default=None, max_length=200)
    tts_rate: float | None = Field(default=None, ge=0.5, le=2.0)
    tts_pitch: float | None = Field(default=None, ge=0.0, le=2.0)
    voice_language: str | None = Field(default=None, pattern=r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$")
    voice_auto_send: bool | None = None
    screenshot_auto_refresh: int | None = Field(default=None, ge=0, le=300)
    attach_screenshot: bool | None = None
    agent_max_steps: int | None = Field(default=None, ge=1, le=30)
    agent_max_retries: int | None = Field(default=None, ge=0, le=5)
    browser_headless: bool | None = None
    browser_allowed_domains: list[str] | None = None
    browser_persistent_profile: bool | None = None
    search_provider: Literal["auto", "tavily", "brave", "serper", "searxng", "open_public"] | None = None
    clipboard_enabled: bool | None = None
    # Stage 6 Ultimate
    personality_mode: Literal[
        "normal", "concise", "detailed", "developer", "professional", "voice_conversation"
    ] | None = None
    interaction_mode: Literal["text_only", "voice_only", "combined"] | None = None
    response_length: Literal["short", "balanced", "detailed"] | None = None
    assistant_greeting: str | None = Field(default=None, max_length=240)
    voice_mode: Literal["push_to_talk", "hands_free"] | None = None
    wake_word_enabled: bool | None = None
    wake_word: str | None = Field(default=None, max_length=60)
    voice_input_device: str | None = Field(default=None, max_length=200)
    voice_output_device: str | None = Field(default=None, max_length=200)
    vad_sensitivity: float | None = Field(default=None, ge=0.05, le=1.0)
    noise_suppression: bool | None = None
    context_enabled: bool | None = None
    context_ttl_minutes: int | None = Field(default=None, ge=5, le=1440)
    context_share_active_app: bool | None = None
    context_share_browser: bool | None = None
    context_share_project: bool | None = None
    memory_auto_extract: bool | None = None
    memory_semantic_enabled: bool | None = None
    cloud_upload_disclosure_required: bool | None = None
    proactive_enabled: bool | None = None

    @field_validator("browser_allowed_domains")
    @classmethod
    def _clean_domains(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        cleaned = []
        for item in v:
            dom = item.strip().lower().removeprefix("https://").removeprefix("http://").split("/")[0]
            if dom and dom not in cleaned:
                cleaned.append(dom)
        return cleaned[:50]


class PreferencesUpdate(BaseModel):
    user_name: str | None = Field(default=None, max_length=80)
    custom_instructions: str | None = Field(default=None, max_length=2000)
    default_save_dir: Literal["Desktop", "Documents", "Downloads"] | None = None

    @field_validator("user_name", "custom_instructions")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return v.strip() if isinstance(v, str) else v


class SettingsStore:
    def get_settings(self) -> dict[str, Any]:
        stored = db.get_kv("settings")
        return {**DEFAULT_SETTINGS, **{k: v for k, v in stored.items() if k in DEFAULT_SETTINGS}}

    def get_preferences(self) -> dict[str, Any]:
        stored = db.get_kv("user_preferences") or db.get_kv("preferences")
        return {**DEFAULT_PREFERENCES, **{k: v for k, v in stored.items() if k in DEFAULT_PREFERENCES}}

    def update_settings(self, update: SettingsUpdate) -> dict[str, Any]:
        values = update.model_dump(exclude_none=True)
        if values:
            db.set_kv("settings", values)
        return self.get_settings()

    def update_preferences(self, update: PreferencesUpdate) -> dict[str, Any]:
        values = update.model_dump(exclude_none=True)
        if values:
            db.set_kv("user_preferences", values)
        return self.get_preferences()

    def reset_settings(self) -> dict[str, Any]:
        db.execute("DELETE FROM settings")
        return self.get_settings()


settings_store = SettingsStore()
