"""MultimodalMemoryManager: metadata + disk TTL storage (no large blobs inside SQLite)."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from config import config
from database import db, utcnow
from multimodal.validator import build_disclosure, validate_upload


def _hydrate(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    out = dict(row)
    out["disclosed_to_cloud"] = bool(out.get("disclosed_to_cloud"))
    for col, key in (("metadata_json", "metadata"), ("analysis_json", "analysis")):
        raw = out.pop(col, None)
        if raw:
            try:
                out[key] = json.loads(raw)
            except Exception:
                out[key] = None
        else:
            out[key] = {} if key == "metadata" else None
    out["cloud_disclosure"] = build_disclosure(out)
    return out


class MultimodalMemoryManager:
    def _ensure_dir(self) -> Path:
        root = config.multimodal_dir.resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root

    def save_upload(
        self,
        filename: str,
        data: bytes,
        *,
        content_type: str | None = None,
        explicit_kind: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        info = validate_upload(filename, data, content_type=content_type, explicit_kind=explicit_kind)
        root = self._ensure_dir()
        uid = f"mm_{uuid.uuid4().hex[:12]}"
        disk_path = (root / f"{uid}{info['ext']}").resolve()
        if root not in disk_path.parents:
            raise PermissionError("Refusing to write upload outside multimodal directory.")
        disk_path.write_bytes(data)
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(minutes=max(5, config.multimodal_retention_minutes))).isoformat(timespec="milliseconds")
        now_iso = now.isoformat(timespec="milliseconds")
        disclosure = build_disclosure({**info, "asset_uid": uid})
        db.execute(
            "INSERT INTO multimodal_assets(asset_uid, kind, filename, mime_type, size_bytes, disk_path, sha256, disclosed_to_cloud, disclosure_note, metadata_json, expires_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)",
            (
                uid,
                info["kind"],
                info["filename"],
                info["mime_type"],
                info["size_bytes"],
                str(disk_path),
                info["sha256"],
                disclosure["data_sent"],
                json.dumps(metadata or {}),
                expires_at,
                now_iso,
            ),
        )
        db.audit("multimodal_uploaded", asset_uid=uid, kind=info["kind"], filename=info["filename"], size_bytes=info["size_bytes"])
        return self.get_asset(uid) or {}

    def get_asset(self, asset_uid: str) -> dict[str, Any] | None:
        return _hydrate(db.query_one("SELECT * FROM multimodal_assets WHERE asset_uid=?", (asset_uid,)))

    def list_assets(self, *, kind: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if kind:
            rows = db.query(
                "SELECT * FROM multimodal_assets WHERE kind=? ORDER BY id DESC LIMIT ?",
                (kind, max(1, min(limit, 200))),
            )
        else:
            rows = db.query("SELECT * FROM multimodal_assets ORDER BY id DESC LIMIT ?", (max(1, min(limit, 200)),))
        return [_hydrate(r) for r in rows if r]  # type: ignore[misc]

    def record_analysis(self, asset_uid: str, analysis: dict[str, Any], *, disclosed_to_cloud: bool) -> dict[str, Any]:
        db.execute(
            "UPDATE multimodal_assets SET analysis_json=?, disclosed_to_cloud=? WHERE asset_uid=?",
            (json.dumps(analysis, default=str)[:32000], 1 if disclosed_to_cloud else 0, asset_uid),
        )
        return self.get_asset(asset_uid) or {}

    def read_bytes(self, asset: dict[str, Any]) -> bytes:
        root = self._ensure_dir()
        p = Path(asset["disk_path"]).resolve()
        if root not in p.parents:
            raise PermissionError("Asset path escapes multimodal storage root.")
        if not p.exists():
            raise FileNotFoundError(f"Asset file for '{asset['asset_uid']}' is no longer on disk (may have expired).")
        return p.read_bytes()

    def delete_asset(self, asset_uid: str) -> bool:
        asset = db.query_one("SELECT * FROM multimodal_assets WHERE asset_uid=?", (asset_uid,))
        if not asset:
            return False
        try:
            Path(asset["disk_path"]).unlink(missing_ok=True)
        except OSError:
            pass
        db.execute("DELETE FROM multimodal_assets WHERE asset_uid=?", (asset_uid,))
        db.audit("multimodal_deleted", asset_uid=asset_uid)
        return True


multimodal_memory = MultimodalMemoryManager()
