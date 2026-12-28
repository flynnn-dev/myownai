"""Controlled download manager for FLYNN Stage 3.

Downloads permitted files into `config.download_dir` (`data/downloads` by default),
prevents overwriting via unique filenames, detects executable files and requires
explicit confirmation, tracks progress/metadata in SQLite `browser_downloads`, and
never executes downloaded files.
"""
from __future__ import annotations

import mimetypes
import re
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx

from browser.browser_security import is_executable_filename, validate_url
from config import config
from database import db, utcnow

MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024  # 50 MB cap


def _safe_filename(url: str, content_disposition: str | None = None, content_type: str | None = None) -> str:
    name = ""
    if content_disposition:
        m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', content_disposition, re.IGNORECASE)
        if m:
            name = unquote(m.group(1)).strip()
    if not name:
        path = unquote(urlparse(url).path)
        name = Path(path).name or "download"
    # Strip path traversal and invalid Windows filename chars
    name = Path(name).name
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(". ") or "download"
    if "." not in name and content_type:
        ext = mimetypes.guess_extension(content_type.split(";")[0].strip())
        if ext:
            name += ext
    return name[:160]


def _unique_path(directory: Path, filename: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / filename
    if not target.exists():
        return target
    stem = target.stem
    suffix = target.suffix
    for idx in range(1, 1000):
        candidate = directory / f"{stem} ({idx}){suffix}"
        if not candidate.exists():
            return candidate
    raise RuntimeError("Could not allocate a unique filename in downloads folder.")


def list_downloads(limit: int = 30) -> list[dict]:
    rows = db.query("SELECT * FROM browser_downloads ORDER BY id DESC LIMIT ?", (limit,))
    for r in rows:
        r["requires_confirmation"] = bool(r["requires_confirmation"])
        r["approved"] = bool(r["approved"])
    return rows


def download_file(
    url: str,
    *,
    confirm_executable: bool = False,
    allowed_domains: list[str] | tuple[str, ...] | None = None,
    allow_private: bool | None = None,
    target_dir: Path | None = None,
    task_id: int | None = None,
) -> dict:
    clean_url = validate_url(url, allowed_domains=allowed_domains, allow_private=allow_private)
    dest_dir = (target_dir or config.download_dir).resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Probe filename from URL before downloading
    url_name = _safe_filename(clean_url)
    if is_executable_filename(url_name) and not confirm_executable:
        now = utcnow()
        cur = db.execute(
            "INSERT INTO browser_downloads(task_id, url, filename, file_path, content_type, size_bytes, "
            "status, requires_confirmation, approved, error, created_at) VALUES (?, ?, ?, ?, '', 0, "
            "'WAITING_CONFIRMATION', 1, 0, ?, ?)",
            (
                task_id,
                clean_url,
                url_name,
                str(dest_dir / url_name),
                "Executable download requires explicit confirmation.",
                now,
            ),
        )
        db.audit("download_blocked_executable", url=clean_url, filename=url_name)
        raise PermissionError(
            f"'{url_name}' appears to be an executable file. Explicit confirmation (confirm_executable=true) is required."
        )

    host = (urlparse(clean_url).hostname or "").lower()
    trust_env = host not in ("127.0.0.1", "localhost", "::1")
    now = utcnow()
    rec_cur = db.execute(
        "INSERT INTO browser_downloads(task_id, url, filename, file_path, content_type, size_bytes, "
        "status, requires_confirmation, approved, created_at) VALUES (?, ?, ?, ?, '', 0, 'DOWNLOADING', ?, ?, ?)",
        (task_id, clean_url, url_name, str(dest_dir / url_name), int(is_executable_filename(url_name)), int(confirm_executable), now),
    )
    dl_id = int(rec_cur.lastrowid)

    try:
        with httpx.Client(timeout=30.0, follow_redirects=True, trust_env=trust_env) as client:
            with client.stream("GET", clean_url, headers={"User-Agent": "FLYNN-AI/3.0"}) as resp:
                resp.raise_for_status()
                # Re-validate final URL after any redirects against SSRF/domain allowlist
                validate_url(str(resp.url), allowed_domains=allowed_domains, allow_private=allow_private)
                ctype = (resp.headers.get("content-type") or "application/octet-stream").split(";")[0].strip()
                disp = resp.headers.get("content-disposition")
                final_name = _safe_filename(str(resp.url), disp, ctype)

                if is_executable_filename(final_name) and not confirm_executable:
                    db.execute(
                        "UPDATE browser_downloads SET filename=?, content_type=?, status='WAITING_CONFIRMATION', "
                        "requires_confirmation=1, error=? WHERE id=?",
                        (final_name, ctype, "Server returned executable file; confirmation required.", dl_id),
                    )
                    raise PermissionError(
                        f"'{final_name}' is an executable file ({ctype}). Explicit confirmation is required."
                    )

                dest_path = _unique_path(dest_dir, final_name)
                total = 0
                with open(dest_path, "wb") as fh:
                    for chunk in resp.iter_bytes(65536):
                        total += len(chunk)
                        if total > MAX_DOWNLOAD_BYTES:
                            fh.close()
                            dest_path.unlink(missing_ok=True)
                            raise ValueError(f"Download exceeds {MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB safety limit.")
                        fh.write(chunk)

        db.execute(
            "UPDATE browser_downloads SET filename=?, file_path=?, content_type=?, size_bytes=?, status='COMPLETED' WHERE id=?",
            (dest_path.name, str(dest_path), ctype, total, dl_id),
        )
        db.audit("file_downloaded", download_id=dl_id, filename=dest_path.name, size_bytes=total, content_type=ctype)
        row = db.query_one("SELECT * FROM browser_downloads WHERE id=?", (dl_id,))
        assert row is not None
        row["requires_confirmation"] = bool(row["requires_confirmation"])
        row["approved"] = bool(row["approved"])
        return row
    except Exception as exc:
        db.execute("UPDATE browser_downloads SET status='FAILED', error=? WHERE id=?", (str(exc)[:400], dl_id))
        raise
