"""Browser URL validation, SSRF protection, sensitive-action & challenge detection."""
from __future__ import annotations

import ipaddress
import re
import socket
from urllib.parse import urlparse

from config import config

_SENSITIVE_FIELD_RE = re.compile(
    r"(?i)\b(password|passwd|passcode|pin|cvv|cvc|card.?number|credit.?card|ssn|security.?code|otp|2fa)\b"
)
_HIGH_RISK_ACTION_RE = re.compile(
    r"(?i)\b(buy now|place order|complete purchase|pay now|checkout|confirm payment|submit order|"
    r"delete account|publish|post reply|send message|transfer|wire funds|confirm purchase)\b"
)
_CAPTCHA_TEXT_RE = re.compile(
    r"(?i)(verify you are human|are you a robot|i'?m not a robot|recaptcha|hcaptcha|cloudflare turnstile|"
    r"enter (?:the )?(?:two[- ]factor|2fa|verification) code|multi[- ]factor authentication)"
)

EXECUTABLE_EXTENSIONS = frozenset({
    ".exe", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse",
    ".wsf", ".wsh", ".scr", ".dll", ".com", ".pif", ".jar", ".hta", ".reg",
    ".appx", ".msix", ".lnk",
})

_BLOCKED_HOST_SUFFIXES = (".local", ".internal", ".localhost", ".arpa", ".home")


def _is_forbidden_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_url(
    url: str,
    allowed_domains: list[str] | tuple[str, ...] | None = None,
    *,
    allow_private: bool | None = None,
) -> str:
    """Validate an HTTP/HTTPS URL and block SSRF / private-network / disallowed domains."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("URL is required.")
    raw = url.strip()
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        raise PermissionError(f"Blocked URL scheme '{parsed.scheme}'. Only http:// and https:// are permitted.")
    if parsed.username or parsed.password:
        raise PermissionError("URLs containing embedded credentials are blocked for security.")

    host = (parsed.hostname or "").lower().strip(".")
    if not host:
        raise ValueError("URL must include a hostname.")

    allow_priv = config.browser_allow_local if allow_private is None else allow_private

    if not allow_priv:
        if host in ("localhost", "0.0.0.0", "::1") or any(host.endswith(s) for s in _BLOCKED_HOST_SUFFIXES):
            raise PermissionError(f"SSRF protection blocked local/internal host '{host}'.")
        if _is_forbidden_ip(host):
            raise PermissionError(f"SSRF protection blocked private/loopback IP '{host}'.")
        try:
            infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
            for info in infos:
                addr = info[4][0].split("%")[0]
                if _is_forbidden_ip(addr):
                    raise PermissionError(f"SSRF protection blocked host '{host}' resolving to private IP {addr}.")
        except socket.gaierror:
            # Allow Playwright itself to surface DNS errors cleanly for public hostnames when offline.
            pass

    domains = [d.lower().strip().lstrip(".") for d in (allowed_domains or ()) if d and d.strip()]
    if domains and not any(host == d or host.endswith("." + d) for d in domains):
        raise PermissionError(f"Domain '{host}' is not in the configured browser allowlist: {', '.join(domains)}.")

    return raw


def is_sensitive_field(descriptor: str) -> bool:
    return bool(_SENSITIVE_FIELD_RE.search(descriptor or ""))


def is_high_risk_action_text(text: str) -> bool:
    return bool(_HIGH_RISK_ACTION_RE.search(text or ""))


def is_executable_filename(filename: str) -> bool:
    low = (filename or "").strip().lower()
    return any(low.endswith(ext) for ext in EXECUTABLE_EXTENSIONS)


def detect_auth_or_captcha(url: str, title: str, text: str) -> dict | None:
    """Detect manual login / MFA / CAPTCHA gates so FLYNN stops and asks the user."""
    sample = f"{title}\n{text[:2000]}"
    if _CAPTCHA_TEXT_RE.search(sample):
        return {
            "kind": "captcha_or_mfa",
            "message": "A human verification, CAPTCHA, or MFA challenge was detected. "
                       "Please complete it manually in the browser window.",
            "url": url,
        }
    return None


def sanitize_untrusted_text(text: str, max_chars: int = 8000) -> str:
    clean = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text or "")
    clean = re.sub(r"\n{3,}", "\n\n", clean).strip()
    if len(clean) > max_chars:
        clean = clean[:max_chars] + "..."
    return clean
