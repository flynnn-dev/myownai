"""Cloud intelligence: OpenAI or Google Gemini (via OpenAI-compatible REST endpoint)."""
from __future__ import annotations

import time
from urllib.parse import urlparse

import httpx

from ai import gemini_sdk
from ai.provider import ChatMessage, LLMProvider, ProviderError, ProviderStatus
from config import config


def _use_gemini_sdk() -> bool:
    return (
        config.cloud_provider_kind == "gemini"
        and gemini_sdk.is_sdk_ready()
        and "generativelanguage.googleapis.com" in config.gemini_base_url.lower()
    )


def _error_detail(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        # Gemini OpenAI-compat endpoint returns error arrays: [{"error": {"message": ...}}]
        if isinstance(data, list) and data and isinstance(data[0], dict):
            data = data[0]
        if isinstance(data, dict):
            msg = data.get("error", {}).get("message") if isinstance(data.get("error"), dict) else data.get("error")
            if msg:
                return str(msg)[:300]
    except Exception:
        pass
    return resp.text[:300] or resp.reason_phrase


def _friendly(resp: httpx.Response, label: str | None = None) -> str:
    name = label or config.cloud_label
    key_env = "GEMINI_API_KEY" if config.cloud_provider_kind == "gemini" else "OPENAI_API_KEY"
    detail = _error_detail(resp)
    if resp.status_code == 401:
        return f"Invalid or missing {name} API key (401). Check {key_env} in .env."
    if resp.status_code == 403:
        return f"{name} denied access (403): {detail}"
    if resp.status_code == 404:
        return f"Model not found or not accessible (404): {detail}"
    if resp.status_code == 429:
        return f"{name} rate limit or quota exceeded (429): {detail}"
    if resp.status_code >= 500:
        return f"{name} service error ({resp.status_code}): {detail}"
    return f"{name} request failed ({resp.status_code}): {detail}"


def _effective_model(model: str) -> str:
    cleaned = (model or "").strip().removeprefix("models/")
    if config.cloud_provider_kind == "gemini":
        if not cleaned or cleaned.startswith(("gpt-", "o1", "o3")):
            return config.gemini_model.removeprefix("models/")
    return cleaned or config.cloud_default_model.removeprefix("models/")


class OpenAIProvider(LLMProvider):
    name = "cloud"

    def __init__(self) -> None:
        self.label = config.cloud_label
        self.base_url = config.cloud_base_url
        self.timeout = config.ai_timeout
        hostname = (urlparse(self.base_url).hostname or "").lower()
        self._trust_env = hostname not in ("127.0.0.1", "localhost", "::1")

    def _client(self, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=timeout, trust_env=self._trust_env)

    def is_configured(self) -> bool:
        return bool(config.cloud_api_key)

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {config.cloud_api_key}", "Content-Type": "application/json"}

    @staticmethod
    def _convert(messages: list[ChatMessage]) -> list[dict]:
        out = []
        for m in messages:
            images = m.get("images") or []
            if images:
                parts: list[dict] = [{"type": "text", "text": m.get("content", "")}]
                for img in images:
                    parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img}",
                                                                     "detail": "high"}})
                out.append({"role": m["role"], "content": parts})
            else:
                out.append({"role": m["role"], "content": m.get("content", "")})
        return out

    async def chat(self, messages: list[ChatMessage], model: str, *, json_mode: bool, temperature: float) -> str:
        if not self.is_configured():
            raise ProviderError("No cloud API key is set (configure OPENAI_API_KEY or GEMINI_API_KEY in .env).")
        eff_model = _effective_model(model)
        if _use_gemini_sdk():
            return await gemini_sdk.generate_content(
                messages, model=eff_model, json_mode=json_mode, temperature=temperature
            )
        payload: dict = {"model": eff_model, "messages": self._convert(messages), "temperature": temperature}
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            async with self._client(self.timeout) as client:
                resp = await client.post(f"{self.base_url}/chat/completions", headers=self._headers(), json=payload)
                # Some reasoning models only accept the default temperature - retry without it.
                if resp.status_code == 400 and "temperature" in _error_detail(resp).lower():
                    payload.pop("temperature", None)
                    resp = await client.post(f"{self.base_url}/chat/completions", headers=self._headers(),
                                             json=payload)
                if resp.status_code == 400 and json_mode and "response_format" in _error_detail(resp).lower():
                    payload.pop("response_format", None)
                    resp = await client.post(f"{self.base_url}/chat/completions", headers=self._headers(),
                                             json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderError(f"{self.label} request timed out after {self.timeout:.0f}s.") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Cannot reach {self.label} ({type(exc).__name__}). Check your internet connection.") from exc
        if resp.status_code != 200:
            raise ProviderError(_friendly(resp, self.label))
        try:
            data = resp.json()
            content = data["choices"][0]["message"].get("content") or ""
        except (ValueError, KeyError, IndexError) as exc:
            raise ProviderError(f"{self.label} returned an unexpected response.") from exc
        if not content.strip():
            raise ProviderError(f"{self.label} returned an empty response.")
        return content

    async def stream(self, messages: list[ChatMessage], model: str, *, temperature: float):
        """Yield text chunks using Gemini SDK streaming, or a single chunk fallback."""
        if not self.is_configured():
            raise ProviderError("No cloud API key is set (configure OPENAI_API_KEY or GEMINI_API_KEY in .env).")
        eff_model = _effective_model(model)
        if _use_gemini_sdk():
            async for chunk in gemini_sdk.generate_content_stream(messages, model=eff_model, temperature=temperature):
                yield chunk
            return
        text = await self.chat(messages, eff_model, json_mode=False, temperature=temperature)
        yield text

    async def check(self, model: str) -> ProviderStatus:
        now = time.time()
        eff_model = _effective_model(model)
        if not self.is_configured():
            return ProviderStatus(self.name, self.label, False, False, eff_model,
                                  "Not configured - set GEMINI_API_KEY or OPENAI_API_KEY in .env", None, now)
        if _use_gemini_sdk():
            ok, detail, latency = await gemini_sdk.check_model(eff_model)
            return ProviderStatus(self.name, self.label, True, ok, eff_model, detail, latency, now)
        started = time.perf_counter()
        try:
            async with self._client(10) as client:
                resp = await client.get(f"{self.base_url}/models/{eff_model}", headers=self._headers())
        except httpx.HTTPError as exc:
            return ProviderStatus(self.name, self.label, True, False, eff_model,
                                  f"Unreachable ({type(exc).__name__})", None, now)
        latency = int((time.perf_counter() - started) * 1000)
        if resp.status_code == 200:
            return ProviderStatus(self.name, self.label, True, True, eff_model, "Connected", latency, now)
        return ProviderStatus(self.name, self.label, True, False, eff_model, _friendly(resp, self.label), latency, now)

    async def list_models(self) -> list[str]:
        if not self.is_configured():
            return []
        if _use_gemini_sdk():
            return await gemini_sdk.list_models()
        try:
            async with self._client(15) as client:
                resp = await client.get(f"{self.base_url}/models", headers=self._headers())
        except httpx.HTTPError as exc:
            raise ProviderError(f"Cannot reach {self.label} ({type(exc).__name__}).") from exc
        if resp.status_code != 200:
            raise ProviderError(_friendly(resp, self.label))
        ids = [str(m.get("id", "")).removeprefix("models/") for m in resp.json().get("data", [])]
        skip = (
            "embedding", "whisper", "tts", "dall-e", "moderation", "davinci", "babbage", "audio", "realtime",
            "transcribe", "image", "search", "live", "imagen", "veo", "aqa",
        )
        chat_models = [i for i in ids if i and not any(s in i.lower() for s in skip)]
        return sorted(set(chat_models))

    async def transcribe(self, audio: bytes, filename: str, content_type: str, language: str | None) -> str:
        if not config.openai_api_key:
            raise ProviderError(
                "Server-side Whisper transcription needs OPENAI_API_KEY in .env (browser Speech Recognition still works)."
            )
        data = {"model": config.openai_transcribe_model}
        if language:
            data["language"] = language.split("-")[0]
        try:
            async with self._client(self.timeout) as client:
                resp = await client.post(
                    f"{config.openai_base_url}/audio/transcriptions",
                    headers={"Authorization": f"Bearer {config.openai_api_key}"},
                    data=data,
                    files={"file": (filename, audio, content_type)},
                )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Cannot reach OpenAI for transcription ({type(exc).__name__}).") from exc
        if resp.status_code != 200:
            raise ProviderError(_friendly(resp, "OpenAI"))
        return (resp.json().get("text") or "").strip()
