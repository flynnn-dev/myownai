"""FailureClassifier: maps raw tool/provider errors into structured failure classes."""
from __future__ import annotations


class FailureClassifier:
    def classify(self, error: str | None) -> str:
        if not error:
            return "none"
        low = error.lower()
        if "approval" in low or "awaiting_approval" in low or "hash" in low:
            return "approval_required"
        if "permission" in low or "not permitted" in low or "forbidden" in low or "403" in low:
            return "permission_denied"
        if "ambiguous" in low or "which project" in low or "clarif" in low:
            return "ambiguous_context"
        if "rate limit" in low or "429" in low or "quota" in low:
            return "rate_limit"
        if "timeout" in low or "timed out" in low or "504" in low:
            return "timeout"
        if "503" in low or "unreachable" in low or "network" in low or "connection" in low or "unavailable" in low:
            return "transient_network"
        if "not found" in low or "no such file" in low or "404" in low:
            return "not_found"
        if "invalid" in low or "validation" in low or "422" in low:
            return "validation_error"
        return "execution_error"


failure_classifier = FailureClassifier()
