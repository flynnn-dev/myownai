"""Local intelligence: Ollama REST API (http://127.0.0.1:11434 by default)."""
from __future__ import annotations

import time
from urllib.parse import urlparse

import httpx

from ai.provider import ChatMessage, LLMProvider, ProviderError, ProviderStatus
from config import config


def _matches(installed: list[str], model: str) -> bool:
    want = model if ":" in model else f"{model}:latest"
    return any(name == model or name == want for name in installed)


class OllamaProvider(LLMProvider):
    name = "local"
    label = "Ollama"

    def __init__(self) -> None:
        self.host = config.ollama_host
        self.timeout = max(config.ai_timeout, 120.0)  # first load of a local model can be slow
        hostname = (urlparse(self.host).hostname or "").lower()
        # Never route local Ollama traffic through a system HTTP proxy.
        self._trust_env = hostname not in ("127.0.0.1", "localhost", "::1")

    def _client(self, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=timeout, trust_env=self._trust_env)

    def is_configured(self) -> bool:
        return bool(self.host)

    async def _installed(self, client: httpx.AsyncClient) -> list[str]:
        resp = await client.get(f"{self.host}/api/tags")
        resp.raise_for_status()
        return [m.get("name", "") for m in resp.json().get("models", [])]

    async def chat(self, messages: list[ChatMessage], model: str, *, json_mode: bool, temperature: float) -> str:
        converted = []
        for m in messages:
            item = {"role": m["role"], "content": m.get("content", "")}
            if m.get("images"):
                item["images"] = m["images"]
            converted.append(item)
        payload: dict = {
            "model": model,
            "messages": converted,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if json_mode:
            payload["format"] = "json"
        try:
            async with self._client(self.timeout) as client:
                resp = await client.post(f"{self.host}/api/chat", json=payload)
        except httpx.ConnectError as exc:
            raise ProviderError(
                f"Ollama is not running at {self.host}. Start the Ollama app or run 'ollama serve'."
            ) from exc
        except httpx.TimeoutException as exc:
            raise ProviderError(f"Ollama timed out after {self.timeout:.0f}s (model may still be loading).") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama request failed ({type(exc).__name__}).") from exc
        if resp.status_code == 404:
            raise ProviderError(f"Model '{model}' is not installed. Run: ollama pull {model}")
        if resp.status_code != 200:
            detail = resp.text[:300]
            try:
                detail = resp.json().get("error", detail)
            except ValueError:
                pass
            raise ProviderError(f"Ollama error ({resp.status_code}): {detail}")
        try:
            content = resp.json()["message"]["content"]
        except (ValueError, KeyError) as exc:
            raise ProviderError("Ollama returned an unexpected response.") from exc
        if not content.strip():
            raise ProviderError("Ollama returned an empty response.")
        return content

    async def check(self, model: str) -> ProviderStatus:
        now = time.time()
        started = time.perf_counter()
        try:
            async with self._client(4) as client:
                installed = await self._installed(client)
        except httpx.ConnectError:
            return ProviderStatus(self.name, self.label, True, False, model,
                                  f"Ollama not running at {self.host}", None, now)
        except httpx.HTTPError as exc:
            return ProviderStatus(self.name, self.label, True, False, model,
                                  f"Ollama unreachable ({type(exc).__name__})", None, now)
        latency = int((time.perf_counter() - started) * 1000)
        if not _matches(installed, model):
            hint = f"Model '{model}' not installed - run: ollama pull {model}"
            return ProviderStatus(self.name, self.label, True, False, model, hint, latency, now)
        return ProviderStatus(self.name, self.label, True, True, model, "Connected", latency, now)

    async def list_models(self) -> list[str]:
        try:
            async with self._client(5) as client:
                return sorted(await self._installed(client))
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama not reachable at {self.host}.") from exc
