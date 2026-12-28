"""Hybrid AI provider manager.

Modes
-----
cloud  : OpenAI only.
local  : Ollama only.
hybrid : OpenAI first, automatically falls back to Ollama when the cloud
         request fails (no key, network error, quota, outage, bad model...).
"""
from __future__ import annotations

import asyncio
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, TypedDict

from config import PROVIDER_MODES

log = logging.getLogger("flynn.ai")


class ProviderError(Exception):
    """A provider failed in a way that is safe to show to the user."""


class ChatMessage(TypedDict, total=False):
    role: str  # "system" | "user" | "assistant"
    content: str
    images: list[str]  # base64-encoded JPEG/PNG images (vision models only)


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    latency_ms: int
    fallback_used: bool = False
    errors: list[str] = field(default_factory=list)


@dataclass
class ProviderStatus:
    name: str
    label: str
    configured: bool
    available: bool
    model: str
    detail: str
    latency_ms: int | None = None
    checked_at: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "configured": self.configured,
            "available": self.available,
            "model": self.model,
            "detail": self.detail,
            "latency_ms": self.latency_ms,
            "checked_at": self.checked_at,
        }


class LLMProvider(ABC):
    name: str = "base"
    label: str = "Base"

    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    async def chat(
        self, messages: list[ChatMessage], model: str, *, json_mode: bool, temperature: float
    ) -> str: ...

    @abstractmethod
    async def check(self, model: str) -> ProviderStatus: ...

    @abstractmethod
    async def list_models(self) -> list[str]: ...


class ProviderManager:
    STATUS_TTL = 15.0

    def __init__(self, cloud: LLMProvider, local: LLMProvider, settings_getter):
        self.providers: dict[str, LLMProvider] = {"cloud": cloud, "local": local}
        self._settings = settings_getter
        self._status_cache: dict[str, ProviderStatus] = {}
        self._status_lock = asyncio.Lock()
        self.last_used: dict[str, Any] | None = None

    # ---------------------------------------------------------------- utils
    def _model_for(self, name: str) -> str:
        s = self._settings()
        return s["openai_model"] if name == "cloud" else s["ollama_model"]

    def mode(self) -> str:
        mode = self._settings().get("provider_mode", "hybrid")
        return mode if mode in PROVIDER_MODES else "hybrid"

    def order(self) -> list[str]:
        mode = self.mode()
        if mode == "cloud":
            return ["cloud"]
        if mode == "local":
            return ["local"]
        return ["cloud", "local"]

    # ----------------------------------------------------------- completion
    async def complete(self, messages: list[ChatMessage], *, json_mode: bool = True) -> LLMResult:
        settings = self._settings()
        temperature = float(settings.get("temperature", 0.4))
        errors: list[str] = []
        order = self.order()
        for idx, name in enumerate(order):
            provider = self.providers[name]
            model = self._model_for(name)
            if not provider.is_configured():
                errors.append(f"{provider.label}: not configured")
                continue
            started = time.perf_counter()
            try:
                text = await provider.chat(messages, model, json_mode=json_mode, temperature=temperature)
            except ProviderError as exc:
                errors.append(f"{provider.label}: {exc}")
                log.warning("Provider %s failed: %s", name, exc)
                self._mark_unavailable(name, model, str(exc))
                continue
            except Exception as exc:  # unexpected - never crash the chat
                log.exception("Provider %s crashed", name)
                errors.append(f"{provider.label}: unexpected error ({type(exc).__name__})")
                self._mark_unavailable(name, model, str(exc))
                continue
            latency = int((time.perf_counter() - started) * 1000)
            result = LLMResult(
                text=text, provider=name, model=model, latency_ms=latency, fallback_used=idx > 0, errors=errors
            )
            self.last_used = {"provider": name, "model": model, "latency_ms": latency, "at": time.time(),
                              "fallback_used": idx > 0}
            self._status_cache[name] = ProviderStatus(
                name, provider.label, True, True, model, "Responding", latency, time.time()
            )
            return result
        raise ProviderError(
            "No AI provider could answer. " + " | ".join(errors)
            if errors
            else "No AI provider is available for the selected mode."
        )

    def _mark_unavailable(self, name: str, model: str, detail: str) -> None:
        p = self.providers[name]
        self._status_cache[name] = ProviderStatus(name, p.label, p.is_configured(), False, model, detail[:300],
                                                  None, time.time())

    # --------------------------------------------------------------- status
    async def status(self, force: bool = False) -> dict[str, Any]:
        async with self._status_lock:
            now = time.time()
            tasks = {}
            for name, provider in self.providers.items():
                cached = self._status_cache.get(name)
                model = self._model_for(name)
                if force or cached is None or now - cached.checked_at > self.STATUS_TTL or cached.model != model:
                    tasks[name] = asyncio.create_task(provider.check(model))
            for name, task in tasks.items():
                try:
                    self._status_cache[name] = await task
                except Exception as exc:  # pragma: no cover - defensive
                    self._mark_unavailable(name, self._model_for(name), f"Status check failed: {exc}")
        statuses = {name: st.to_dict() for name, st in self._status_cache.items()}
        active = None
        for name in self.order():
            if statuses.get(name, {}).get("available"):
                active = name
                break
        return {
            "mode": self.mode(),
            "order": self.order(),
            "active": active,
            "active_label": self.providers[active].label if active else None,
            "active_model": self._model_for(active) if active else None,
            "providers": statuses,
            "last_used": self.last_used,
        }

    async def list_models(self, name: str) -> list[str]:
        if name not in self.providers:
            raise ProviderError(f"Unknown provider '{name}'")
        return await self.providers[name].list_models()

    async def stream(self, messages: list[ChatMessage]):
        """Stream chunks from the active provider with automatic fallback before first chunk."""
        settings = self._settings()
        temperature = float(settings.get("temperature", 0.4))
        errors: list[str] = []
        for idx, name in enumerate(self.order()):
            provider = self.providers[name]
            model = self._model_for(name)
            if not provider.is_configured():
                errors.append(f"{provider.label}: not configured")
                continue
            emitted = False
            started = time.perf_counter()
            try:
                stream_fn = getattr(provider, "stream", None)
                if callable(stream_fn):
                    async for chunk in stream_fn(messages, model, temperature=temperature):
                        emitted = True
                        yield {"type": "chunk", "text": chunk, "provider": name, "model": model, "fallback_used": idx > 0}
                else:
                    text = await provider.chat(messages, model, json_mode=False, temperature=temperature)
                    emitted = True
                    yield {"type": "chunk", "text": text, "provider": name, "model": model, "fallback_used": idx > 0}
                latency = int((time.perf_counter() - started) * 1000)
                self.last_used = {
                    "provider": name, "model": model, "latency_ms": latency, "at": time.time(), "fallback_used": idx > 0,
                }
                yield {"type": "meta", "provider": name, "model": model, "latency_ms": latency, "fallback_used": idx > 0, "errors": errors}
                return
            except ProviderError as exc:
                errors.append(f"{provider.label}: {exc}")
                log.warning("Streaming provider %s failed: %s", name, exc)
                if emitted:
                    raise
                continue
            except Exception as exc:
                errors.append(f"{provider.label}: unexpected error ({type(exc).__name__})")
                if emitted:
                    raise ProviderError(f"{provider.label} stream interrupted: {exc}") from exc
                continue
        raise ProviderError("No AI provider could stream a response. " + " | ".join(errors))
