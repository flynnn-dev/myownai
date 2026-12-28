"""Workspace filesystem security, secret exclusion & redaction rules."""
from __future__ import annotations

import os
import re
from pathlib import Path

from config import config

SAFE_ENV_TEMPLATES = frozenset({".env.example", ".env.sample", ".env.template", ".env.dist"})

_SECRET_EXTENSIONS = frozenset({".pem", ".key", ".pfx", ".p12", ".jks", ".keystore", ".kdbx", ".ppk"})
_SECRET_FILENAMES = frozenset({
    "secrets.json",
    "secrets.yaml",
    "secrets.yml",
    "credentials.json",
    ".npmrc",
    ".pypirc",
    ".netrc",
    ".git-credentials",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
})

_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----", re.DOTALL
)
_SECRET_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z\-_]{30,}\b"),
]
_BEARER_RE = re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9\-._~+/]+=*")

_ENV_SECRET_ASSIGN_RE = re.compile(
    r"(?im)^(\s*(?:export\s+)?[A-Z0-9_]*(?:API_KEY|SECRET|PASSWORD|PASSWD|PRIVATE_KEY|ACCESS_TOKEN|AUTH_TOKEN|CLIENT_SECRET|DB_PASS(?:WORD)?)[A-Z0-9_]*\s*[:=]\s*)([\"']?)([^\r\n\"'#]+)\2"
)


def _blocked_system_roots() -> tuple[Path, ...]:
    candidates = [
        os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows",
        os.environ.get("ProgramFiles") or r"C:\Program Files",
        os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)",
        os.environ.get("ProgramData") or r"C:\ProgramData",
    ]
    roots = []
    for c in candidates:
        try:
            roots.append(Path(c).resolve())
        except Exception:
            pass
    return tuple(roots)


def is_secret_path(rel_path: str | Path) -> bool:
    """Return True if a path refers to credentials, private keys, or sensitive env files."""
    name = Path(str(rel_path)).name.lower()
    if name in SAFE_ENV_TEMPLATES:
        return False
    if name == ".env" or name.startswith(".env."):
        return True
    if name in _SECRET_FILENAMES:
        return True
    if any(name.startswith(prefix) for prefix in ("id_rsa", "id_ed25519", "id_ecdsa", "id_dsa")):
        return True
    if "service-account" in name and name.endswith(".json"):
        return True
    if Path(name).suffix.lower() in _SECRET_EXTENSIONS:
        return True
    return False


def redact_secrets(text: str) -> str:
    """Redact common API keys, private keys, bearer tokens, and secret assignments."""
    if not text:
        return text
    out = _PRIVATE_KEY_RE.sub("[REDACTED PRIVATE KEY]", text)
    for pat in _SECRET_PATTERNS:
        out = pat.sub("[REDACTED_SECRET]", out)
    out = _BEARER_RE.sub(r"\1[REDACTED_TOKEN]", out)
    out = _ENV_SECRET_ASSIGN_RE.sub(r"\1\2[REDACTED]\2", out)
    return out


def validate_project_root(path: str | Path, *, must_exist: bool = True) -> Path:
    """Validate that a directory is safe and authorized to register as a project workspace."""
    if not str(path).strip():
        raise ValueError("Project path is required.")
    raw = Path(str(path).strip()).expanduser()
    resolved = raw.resolve()

    # Reject bare drive roots (e.g. C:\, D:\)
    if resolved == resolved.parent:
        raise PermissionError(f"Registering drive root '{resolved}' as a project workspace is forbidden.")

    # Reject Windows OS/system directories
    for sys_root in _blocked_system_roots():
        if resolved == sys_root or sys_root in resolved.parents:
            raise PermissionError(f"System directory '{resolved}' cannot be registered as a project workspace.")

    # Enforce explicit FLYNN_DEV_ALLOWED_ROOTS when configured
    allowed = config.dev_allowed_roots
    if allowed:
        in_allowed = any(resolved == root or root in resolved.parents for root in allowed)
        if not in_allowed:
            allowed_str = ", ".join(str(a) for a in allowed)
            raise PermissionError(f"Path '{resolved}' is outside FLYNN_DEV_ALLOWED_ROOTS ({allowed_str}).")

    if must_exist:
        if not resolved.exists():
            raise FileNotFoundError(f"Project directory does not exist: {resolved}")
        if not resolved.is_dir():
            raise ValueError(f"Project path is not a directory: {resolved}")

    return resolved


def normalize_rel_path(rel_path: str) -> str:
    """Normalize a workspace-relative POSIX-style path and reject traversal."""
    if not isinstance(rel_path, str) or not rel_path.strip():
        raise ValueError("Relative file path is required.")
    if "\x00" in rel_path:
        raise PermissionError("Invalid NUL byte in file path.")
    cleaned = rel_path.strip().replace("\\", "/")
    if cleaned.startswith("/") or re.match(r"^[A-Za-z]:", cleaned):
        raise PermissionError(f"Absolute paths are not allowed inside workspace: '{rel_path}'.")
    parts = [p for p in cleaned.split("/") if p not in ("", ".")]
    if not parts:
        raise ValueError("Path resolves to workspace root.")
    if any(p == ".." for p in parts):
        raise PermissionError(f"Path traversal ('..') is blocked: '{rel_path}'.")
    return "/".join(parts)


def resolve_workspace_path(
    project_root: Path,
    rel_path: str,
    *,
    allow_missing: bool = False,
    allow_secret: bool = False,
    allow_root: bool = False,
) -> Path:
    """Resolve a relative path safely inside project_root, blocking traversal, symlinks & secrets."""
    root = project_root.resolve()
    if allow_root and (not rel_path or rel_path.strip() in (".", "/", "\\")):
        return root

    norm = normalize_rel_path(rel_path)
    if not allow_secret and is_secret_path(norm):
        raise PermissionError(f"Access to secret/credential file '{norm}' is blocked.")

    # Walk each segment from root downward to block symlinks pointing outside or anywhere sensitive
    cursor = root
    for segment in norm.split("/"):
        next_path = cursor / segment
        if next_path.is_symlink():
            raise PermissionError(f"Symbolic link access is blocked for security: '{norm}'.")
        cursor = next_path

    resolved = cursor.resolve()
    if resolved != root and root not in resolved.parents:
        raise PermissionError(f"Resolved path '{norm}' escapes authorized project workspace.")

    if not allow_missing and not resolved.exists():
        raise FileNotFoundError(f"File or folder not found in project: '{norm}'.")

    return resolved
