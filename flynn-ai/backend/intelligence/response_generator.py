"""ResponseGenerator: formats clear final replies with provenance and uncertainty notes."""
from __future__ import annotations

import re
from typing import Any


def sanitize_for_speech(text: str) -> str:
    cleaned = re.sub(r"```[\s\S]*?```", " ", text or "")
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"[*_#>~]+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:1500]


class ResponseGenerator:
    def format(
        self,
        text: str,
        *,
        interaction_mode: str = "combined",
        evaluation: dict[str, Any] | None = None,
        sources: list[str] | None = None,
    ) -> dict[str, Any]:
        body = (text or "").strip()
        notes: list[str] = []
        if evaluation:
            if not evaluation.get("has_evidence") and evaluation.get("uncertainty_note"):
                notes.append(f"Note: {evaluation['uncertainty_note']}")
            elif evaluation.get("failure_class") not in (None, "none", ""):
                notes.append(f"Status: {evaluation['failure_class']} — {evaluation.get('uncertainty_note') or 'check details'}")
        if sources:
            notes.append("Sources: " + ", ".join(sources[:5]))
        full = body if not notes else (body + "\n\n" + "\n".join(notes))
        return {
            "text": full,
            "speech_text": "" if interaction_mode == "text_only" else sanitize_for_speech(body),
            "interaction_mode": interaction_mode,
        }


response_generator = ResponseGenerator()
