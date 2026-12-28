"""Shared application services (singletons wired together once)."""
from __future__ import annotations

from ai.cloud import OpenAIProvider
from ai.local import OllamaProvider
from ai.provider import ProviderManager
from memory.settings import settings_store

cloud_provider = OpenAIProvider()
local_provider = OllamaProvider()
provider_manager = ProviderManager(cloud_provider, local_provider, settings_store.get_settings)
