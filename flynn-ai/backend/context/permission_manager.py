"""ContextPermissionManager: controls which live signals enter AI context and redacts secrets."""
from __future__ import annotations

from typing import Any

from memory.settings import settings_store
from workspace.permission_manager import redact_secrets


class ContextPermissionManager:
    def policy(self) -> dict[str, Any]:
        s = settings_store.get_settings()
        return {
            "enabled": bool(s.get("context_enabled", True)),
            "ttl_minutes": int(s.get("context_ttl_minutes", 60)),
            "share_active_app": bool(s.get("context_share_active_app", True)),
            "share_browser": bool(s.get("context_share_browser", True)),
            "share_project": bool(s.get("context_share_project", True)),
        }

    def sanitize(self, text: str, limit: int = 1200) -> str:
        return redact_secrets(str(text or "")).strip()[:limit]


context_permissions = ContextPermissionManager()
