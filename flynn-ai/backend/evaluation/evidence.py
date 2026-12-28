"""EvidenceCollector: distinguishes real observable tool evidence from model text claims."""
from __future__ import annotations

from typing import Any


class EvidenceCollector:
    def collect(self, tool_results: list[dict[str, Any]]) -> dict[str, Any]:
        evidence_items: list[dict[str, Any]] = []
        any_tool_ok = False
        any_tool_failed = False

        for idx, res in enumerate(tool_results or []):
            ok = bool(res.get("ok"))
            if ok:
                any_tool_ok = True
            else:
                any_tool_failed = True
            ev = res.get("evidence")
            if ev and isinstance(ev, dict):
                evidence_items.append({
                    "step": idx,
                    "tool": res.get("tool") or "unknown",
                    "ok": ok,
                    "source": "observed_tool_evidence",
                    "data": ev,
                })
        return {
            "evidence_items": evidence_items,
            "has_evidence": bool(evidence_items),
            "any_tool_ok": any_tool_ok,
            "any_tool_failed": any_tool_failed,
            "basis": "observed_tool_evidence" if evidence_items else "model_text_only",
        }


evidence_collector = EvidenceCollector()
