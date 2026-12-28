"""GeminiOrchestrator: centralized access to capabilities, usage, completion & streaming."""
from __future__ import annotations

from typing import Any, AsyncIterator

from ai import gemini_sdk
from ai.provider import ChatMessage, LLMResult, ProviderManager


class GeminiOrchestrator:
    def __init__(self, manager: ProviderManager) -> None:
        self.manager = manager

    async def complete(self, messages: list[ChatMessage], *, json_mode: bool = False) -> LLMResult:
        return await self.manager.complete(messages, json_mode=json_mode)

    async def stream(self, messages: list[ChatMessage]) -> AsyncIterator[dict[str, Any]]:
        async for ev in self.manager.stream(messages):
            yield ev

    async def capabilities(self, model: str | None = None) -> dict[str, Any]:
        return await gemini_sdk.model_capabilities(model)

    def usage_stats(self, limit: int = 50) -> dict[str, Any]:
        return gemini_sdk.get_usage_stats(limit=limit)

    def status_sync_hint(self) -> dict[str, Any]:
        return {
            "sdk_ready": gemini_sdk.is_sdk_ready(),
            "live_gemini": gemini_sdk.is_live_gemini_endpoint(),
            "api_version": gemini_sdk._api_version(),
        }
