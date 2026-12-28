"""FLYNN configuration.

All secrets come from environment variables (optionally loaded from a `.env`
file in the project root). Nothing in this module is ever sent to the frontend
except the explicitly whitelisted, non-secret values exposed by settings APIs.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BACKEND_DIR.parent

# Load the project-root .env first, then backend/.env (if present) without overriding.
load_dotenv(PROJECT_DIR / ".env", override=False)
load_dotenv(BACKEND_DIR / ".env", override=False)

VERSION = "6.0.0"
PROVIDER_MODES = ("cloud", "local", "hybrid")


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    return value.strip() if value and value.strip() else default


def _env_int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(_env(name, str(default)))
    except ValueError:
        return default


def _env_list(name: str) -> tuple[str, ...]:
    raw = _env(name, "")
    if not raw:
        return ()
    return tuple(item.strip().lower() for item in raw.split(",") if item.strip())


def _safe_user_roots() -> tuple[Path, ...]:
    home = Path.home()
    roots = [home / "Desktop", home / "Documents", home / "Downloads", PROJECT_DIR]
    extra = _env("FLYNN_SAFE_FILE_ROOTS", "")
    if extra:
        for part in extra.split(";"):
            if part.strip():
                roots.append(Path(part.strip()).expanduser())
    return tuple(p.resolve() for p in roots)


@dataclass(frozen=True)
class Config:
    # --- Server -----------------------------------------------------------
    host: str = field(default_factory=lambda: _env("FLYNN_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: _env_int("FLYNN_PORT", 8000))
    allow_remote: bool = field(default_factory=lambda: _env("FLYNN_ALLOW_REMOTE", "false").lower() == "true")
    # Optional fixed API token. If empty, a random token is generated per run.
    api_token: str = field(default_factory=lambda: _env("FLYNN_API_TOKEN"))

    # --- Storage ----------------------------------------------------------
    db_path: Path = field(
        default_factory=lambda: Path(_env("FLYNN_DB_PATH", str(PROJECT_DIR / "data" / "flynn.db")))
    )
    log_dir: Path = field(default_factory=lambda: Path(_env("FLYNN_LOG_DIR", str(PROJECT_DIR / "data" / "logs"))))

    # --- AI ---------------------------------------------------------------
    provider_mode: str = field(default_factory=lambda: _env("FLYNN_PROVIDER_MODE", "hybrid").lower())
    openai_api_key: str = field(default_factory=lambda: _env("OPENAI_API_KEY"))
    openai_base_url: str = field(
        default_factory=lambda: _env("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    )
    openai_model: str = field(default_factory=lambda: _env("OPENAI_MODEL", "gpt-4o-mini"))
    openai_transcribe_model: str = field(default_factory=lambda: _env("OPENAI_TRANSCRIBE_MODEL", "whisper-1"))
    gemini_api_key: str = field(default_factory=lambda: _env("GEMINI_API_KEY"))
    gemini_base_url: str = field(
        default_factory=lambda: _env(
            "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai"
        ).rstrip("/")
    )
    gemini_model: str = field(default_factory=lambda: _env("GEMINI_MODEL", "gemini-3-flash-preview"))
    ollama_host: str = field(default_factory=lambda: _env("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/"))
    ollama_model: str = field(default_factory=lambda: _env("OLLAMA_MODEL", "llama3.2"))
    ai_timeout: float = field(default_factory=lambda: _env_float("FLYNN_AI_TIMEOUT", 90.0))

    # --- Desktop control --------------------------------------------------
    max_type_chars: int = field(default_factory=lambda: _env_int("FLYNN_MAX_TYPE_CHARS", 5000))
    max_actions_per_plan: int = field(default_factory=lambda: _env_int("FLYNN_MAX_ACTIONS", 25))
    safe_file_roots: tuple[Path, ...] = field(default_factory=_safe_user_roots)

    # --- Stage 2 Vision & Autonomous Agent --------------------------------
    vision_max_width: int = field(default_factory=lambda: _env_int("FLYNN_VISION_MAX_WIDTH", 1280))
    agent_max_steps: int = field(default_factory=lambda: _env_int("FLYNN_AGENT_MAX_STEPS", 20))
    agent_max_retries: int = field(default_factory=lambda: _env_int("FLYNN_AGENT_MAX_RETRIES", 2))
    agent_step_timeout: float = field(default_factory=lambda: _env_float("FLYNN_AGENT_STEP_TIMEOUT", 45.0))
    agent_task_timeout: float = field(default_factory=lambda: _env_float("FLYNN_AGENT_TASK_TIMEOUT", 300.0))
    browser_allowed_domains: tuple[str, ...] = field(default_factory=lambda: _env_list("FLYNN_BROWSER_ALLOWED_DOMAINS"))
    browser_headless: bool = field(default_factory=lambda: _env("FLYNN_BROWSER_HEADLESS", "false").lower() == "true")

    # --- Stage 3 Browser Sessions, Downloads & Web Research ----------------
    browser_profile_dir: Path = field(
        default_factory=lambda: Path(_env("FLYNN_BROWSER_PROFILE_DIR", str(PROJECT_DIR / "data" / "browser_profile")))
    )
    download_dir: Path = field(
        default_factory=lambda: Path(_env("FLYNN_DOWNLOAD_DIR", str(PROJECT_DIR / "data" / "downloads")))
    )
    report_dir: Path = field(
        default_factory=lambda: Path(_env("FLYNN_REPORT_DIR", str(PROJECT_DIR / "data" / "reports")))
    )
    browser_allow_local: bool = field(
        default_factory=lambda: _env("FLYNN_ALLOW_LOCAL_BROWSER", "false").lower() == "true"
    )
    search_provider: str = field(default_factory=lambda: _env("FLYNN_SEARCH_PROVIDER", "auto").lower())
    tavily_api_key: str = field(default_factory=lambda: _env("TAVILY_API_KEY"))
    brave_search_api_key: str = field(default_factory=lambda: _env("BRAVE_SEARCH_API_KEY"))
    serper_api_key: str = field(default_factory=lambda: _env("SERPER_API_KEY"))
    searxng_url: str = field(default_factory=lambda: _env("SEARXNG_URL", "").rstrip("/"))
    search_cache_ttl: int = field(default_factory=lambda: _env_int("FLYNN_SEARCH_CACHE_TTL", 600))

    # --- Stage 4 Autonomous Software Engineer & Developer Workspace --------
    projects_root: Path = field(
        default_factory=lambda: Path(_env("FLYNN_PROJECTS_ROOT", str(PROJECT_DIR / "projects")))
    )
    dev_allowed_roots: tuple[Path, ...] = field(
        default_factory=lambda: tuple(
            Path(p.strip()).resolve() for p in _env("FLYNN_DEV_ALLOWED_ROOTS").split(";") if p.strip()
        )
    )
    dev_command_timeout: int = field(default_factory=lambda: _env_int("FLYNN_DEV_COMMAND_TIMEOUT", 180))
    dev_max_file_bytes: int = field(default_factory=lambda: _env_int("FLYNN_DEV_MAX_FILE_BYTES", 512000))
    dev_max_debug_retries: int = field(default_factory=lambda: _env_int("FLYNN_DEV_MAX_DEBUG_RETRIES", 2))

    # --- Stage 5 Advanced Automation & Personal Productivity ----------------
    automation_workspaces: tuple[Path, ...] = field(
        default_factory=lambda: tuple(
            Path(p.strip()).resolve() for p in _env("FLYNN_AUTOMATION_WORKSPACES").split(";") if p.strip()
        )
        or (
            (PROJECT_DIR / "data" / "automation_sandbox").resolve(),
            (Path.home() / "Downloads").resolve(),
            (Path.home() / "Documents").resolve(),
            (Path.home() / "Desktop").resolve(),
            (PROJECT_DIR / "projects").resolve(),
        )
    )
    automation_backup_dir: Path = field(
        default_factory=lambda: Path(_env("FLYNN_AUTOMATION_BACKUP_DIR", str(PROJECT_DIR / "data" / "backups")))
    )
    automation_timezone: str = field(default_factory=lambda: _env("FLYNN_TIMEZONE", "UTC"))
    automation_rate_limit_rpm: int = field(default_factory=lambda: _env_int("FLYNN_RATE_LIMIT_RPM", 600))
    clipboard_monitoring_enabled: bool = field(
        default_factory=lambda: _env("FLYNN_CLIPBOARD_ENABLED", "false").lower() == "true"
    )

    # --- Stage 6 Ultimate: Multimodal, Voice, Context, Memory, Multi-Agent & Proactive ---
    multimodal_dir: Path = field(
        default_factory=lambda: Path(_env("FLYNN_MULTIMODAL_DIR", str(PROJECT_DIR / "data" / "multimodal")))
    )
    multimodal_max_mb: int = field(default_factory=lambda: _env_int("FLYNN_MULTIMODAL_MAX_MB", 25))
    multimodal_retention_minutes: int = field(
        default_factory=lambda: _env_int("FLYNN_MULTIMODAL_RETENTION_MINUTES", 120)
    )
    gemini_embed_model: str = field(default_factory=lambda: _env("GEMINI_EMBED_MODEL", "gemini-embedding-001"))
    gemini_tts_model: str = field(default_factory=lambda: _env("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts"))
    max_agent_depth: int = field(default_factory=lambda: _env_int("FLYNN_MAX_AGENT_DEPTH", 3))
    max_agent_tool_calls: int = field(default_factory=lambda: _env_int("FLYNN_MAX_AGENT_TOOL_CALLS", 12))
    max_agent_timeout: float = field(default_factory=lambda: _env_float("FLYNN_MAX_AGENT_TIMEOUT", 120.0))
    max_concurrent_multimodal: int = field(default_factory=lambda: _env_int("FLYNN_MAX_CONCURRENT_MULTIMODAL", 2))
    proactive_poll_interval: float = field(default_factory=lambda: _env_float("FLYNN_PROACTIVE_POLL_INTERVAL", 10.0))
    resource_cleanup_interval: float = field(
        default_factory=lambda: _env_float("FLYNN_RESOURCE_CLEANUP_INTERVAL", 300.0)
    )

    @property
    def cloud_provider_kind(self) -> str:
        if self.openai_api_key:
            return "openai"
        if self.gemini_api_key:
            return "gemini"
        return "openai"

    @property
    def cloud_api_key(self) -> str:
        return self.openai_api_key or self.gemini_api_key

    @property
    def cloud_base_url(self) -> str:
        if self.openai_api_key:
            return self.openai_base_url
        if self.gemini_api_key:
            return self.gemini_base_url
        return self.openai_base_url

    @property
    def cloud_default_model(self) -> str:
        if self.openai_api_key:
            return self.openai_model
        if self.gemini_api_key:
            return self.gemini_model
        return self.openai_model

    @property
    def cloud_label(self) -> str:
        return "Google Gemini" if self.cloud_provider_kind == "gemini" else "OpenAI"

    @property
    def openai_configured(self) -> bool:
        return bool(self.openai_api_key or self.gemini_api_key)

    @property
    def frontend_dist(self) -> Path:
        return PROJECT_DIR / "frontend" / "dist"


config = Config()

if config.provider_mode not in PROVIDER_MODES:
    object.__setattr__(config, "provider_mode", "hybrid")
