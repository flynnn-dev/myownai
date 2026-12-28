"""Request & WebSocket security: localhost-only, origin checks and per-run API token."""
from __future__ import annotations

import ipaddress
import os
import secrets
import threading
import time
from collections import deque

from fastapi import Request, WebSocket
from fastapi.responses import JSONResponse

from config import config

SESSION_TOKEN = config.api_token or secrets.token_urlsafe(32)
LOCAL_HOSTNAMES = {"127.0.0.1", "localhost", "::1"}
PUBLIC_API_PATHS = {"/api/health", "/api/session"}


class RateLimiter:
    """Thread-safe sliding-window rate limiter keyed by client identifier."""

    def __init__(self, max_requests: int = 600, window_seconds: float = 60.0) -> None:
        self.max_requests = max(1, int(max_requests))
        self.window_seconds = max(1.0, float(window_seconds))
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits.setdefault(key, deque())
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - q[0])))
                return False, retry_after
            q.append(now)
            return True, 0


api_rate_limiter = RateLimiter(config.automation_rate_limit_rpm, 60.0)


def _allowed_origins() -> set[str]:
    origins = set()
    for host in ("127.0.0.1", "localhost"):
        for port in {config.port, 5173, 4173}:
            origins.add(f"http://{host}:{port}")
    extra = os.getenv("FLYNN_ALLOWED_ORIGINS", "")
    origins.update(o.strip().rstrip("/") for o in extra.split(",") if o.strip())
    return origins


ALLOWED_ORIGINS = _allowed_origins()


def _hostname(host_header: str) -> str:
    host = host_header.strip().lower()
    if host.startswith("["):
        return host[1:host.find("]")] if "]" in host else host
    return host.rsplit(":", 1)[0] if ":" in host else host


def _is_loopback(addr: str | None) -> bool:
    if not addr:
        return False
    try:
        return ipaddress.ip_address(addr).is_loopback
    except ValueError:
        return addr == "testclient"  # starlette TestClient


def _deny(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


def check_connection_allowed(headers, client_host: str | None) -> tuple[bool, str]:
    if not config.allow_remote:
        if _hostname(headers.get("host", "")) not in LOCAL_HOSTNAMES | {"testserver"}:
            return False, "Host not allowed. FLYNN only accepts localhost requests."
        if not _is_loopback(client_host):
            return False, "Remote clients are not allowed."

    origin = headers.get("origin")
    if origin and origin.rstrip("/") not in ALLOWED_ORIGINS:
        return False, "Cross-origin request blocked."
    return True, ""


def verify_token(token: str) -> bool:
    return bool(token) and secrets.compare_digest(token, SESSION_TOKEN)


async def verify_websocket(ws: WebSocket) -> bool:
    ok, _reason = check_connection_allowed(ws.headers, ws.client.host if ws.client else None)
    if not ok:
        return False
    token = ws.query_params.get("token", "") or ws.headers.get("x-flynn-token", "")
    return verify_token(token)


async def security_middleware(request: Request, call_next):
    ok, reason = check_connection_allowed(request.headers, request.client.host if request.client else None)
    if not ok:
        return _deny(403, reason)

    path = request.url.path
    if path.startswith("/api/"):
        if path == "/api/session" and request.headers.get("sec-fetch-site") not in (None, "same-origin", "none"):
            return _deny(403, "Session token is only available to the FLYNN dashboard.")
        if path not in PUBLIC_API_PATHS:
            token = request.headers.get("x-flynn-token", "")
            if not verify_token(token):
                return _deny(401, "Missing or invalid FLYNN session token. Reload the dashboard.")
            client_host = request.client.host if request.client else "unknown"
            if client_host != "testclient":
                allowed, retry_after = api_rate_limiter.allow(client_host)
                if not allowed:
                    resp = _deny(429, "Rate limit exceeded. Please slow down and try again.")
                    resp.headers["Retry-After"] = str(retry_after)
                    return resp

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response
