"""TaskOutcomeEvaluator: honest evidence-based task evaluation persisted in SQLite."""
from __future__ import annotations

import json
from typing import Any

from database import db, utcnow
from evaluation.classifier import failure_classifier
from evaluation.evidence import evidence_collector
from evaluation.recovery import recovery_planner


class TaskOutcomeEvaluator:
    def evaluate(
        self,
        *,
        execution_id: int | None = None,
        task_ref: str = "",
        tool_results: list[dict[str, Any]] | None = None,
        error: str | None = None,
        all_idempotent: bool = True,
        persist: bool = True,
    ) -> dict[str, Any]:
        ev = evidence_collector.collect(tool_results or [])
        f_class = failure_classifier.classify(error)
        if f_class == "none" and ev["any_tool_failed"]:
            first_err = next((str(r.get("error") or "tool returned ok=false") for r in (tool_results or []) if not r.get("ok")), "tool failed")
            f_class = failure_classifier.classify(first_err)
            error = error or first_err

        rec = recovery_planner.plan(f_class, error=error, idempotent=all_idempotent)
        tool_succeeded = ev["any_tool_ok"] and not ev["any_tool_failed"]
        has_evidence = ev["has_evidence"]
        completed = bool(f_class == "none" and (tool_succeeded if tool_results else True))
        needs_user_input = f_class in ("approval_required", "ambiguous_context", "permission_denied")

        if f_class != "none":
            confidence = 0.2 if f_class != "approval_required" else 0.9
            uncertainty = f"Stopped due to {f_class}: {(error or '')[:220]}"
        elif has_evidence and tool_succeeded:
            confidence = 0.92
            uncertainty = ""
        else:
            confidence = 0.55
            uncertainty = "No tool evidence was observed; outcome is unverified model output."

        payload = {
            "execution_id": execution_id,
            "task_ref": task_ref,
            "completed": completed,
            "tool_succeeded": tool_succeeded,
            "has_evidence": has_evidence,
            "failure_class": f_class,
            "retry_safe": bool(rec.get("retry_safe")),
            "needs_user_input": needs_user_input,
            "confidence": confidence,
            "uncertainty_note": uncertainty,
            "evidence": ev["evidence_items"],
            "recovery_plan": rec,
        }
        if persist:
            cur = db.execute(
                "INSERT INTO task_evaluations(execution_id, task_ref, completed, tool_succeeded, has_evidence, failure_class, retry_safe, needs_user_input, confidence, uncertainty_note, evidence_json, recovery_plan_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    execution_id,
                    task_ref[:80],
                    1 if completed else 0,
                    1 if tool_succeeded else 0,
                    1 if has_evidence else 0,
                    f_class,
                    1 if rec.get("retry_safe") else 0,
                    1 if needs_user_input else 0,
                    confidence,
                    uncertainty[:500],
                    json.dumps(ev["evidence_items"], default=str)[:16000],
                    json.dumps(rec, default=str)[:4000],
                    utcnow(),
                ),
            )
            payload["id"] = cur.lastrowid
        return payload

    def list_evaluations(self, limit: int = 30) -> list[dict[str, Any]]:
        rows = db.query("SELECT * FROM task_evaluations ORDER BY id DESC LIMIT ?", (max(1, min(limit, 100)),))
        out = []
        for r in rows:
            item = dict(r)
            for k in ("completed", "tool_succeeded", "has_evidence", "retry_safe", "needs_user_input"):
                item[k] = bool(item.get(k))
            for src, dst in (("evidence_json", "evidence"), ("recovery_plan_json", "recovery_plan")):
                raw = item.pop(src, None)
                try:
                    item[dst] = json.loads(raw) if raw else ({} if dst == "recovery_plan" else [])
                except Exception:
                    item[dst] = {} if dst == "recovery_plan" else []
            out.append(item)
        return out


task_evaluator = TaskOutcomeEvaluator()
