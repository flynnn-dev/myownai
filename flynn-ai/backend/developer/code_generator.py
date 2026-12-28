"""Code generator using hybrid AI provider with safe syntax verification."""
from __future__ import annotations

from ai.provider import ChatMessage, ProviderError, ProviderManager
from workspace.file_writer import validate_syntax

_CODE_PROMPT = """You are FLYNN's Senior Software Engineer.
Generate complete, clean, production-ready code for the requested file.
Return ONLY the raw file content (no markdown code fences or prose explanation)."""


def _strip_fences(text: str) -> str:
    s = (text or "").strip()
    if s.startswith("```"):
        lines = s.splitlines()
        lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        return "\n".join(lines).strip() + "\n"
    return s + ("\n" if s and not s.endswith("\n") else "")


async def generate_file_content(
    manager: ProviderManager | None,
    *,
    rel_path: str,
    objective: str,
    summary: str = "",
    context: str = "",
) -> tuple[str | None, str | None]:
    """Generate file content; returns (content, error)."""
    if manager is None:
        return None, "No AI provider configured for code generation."
    messages: list[ChatMessage] = [
        {"role": "system", "content": _CODE_PROMPT},
        {
            "role": "user",
            "content": (
                f"Target file: {rel_path}\n"
                f"Objective: {objective}\n"
                f"File responsibility: {summary}\n"
                f"Project context:\n{context[:2500]}"
            ),
        },
    ]
    try:
        res = await manager.complete(messages, json_mode=False)
        content = _strip_fences(res.text)
        ok, err = validate_syntax(rel_path, content)
        if not ok:
            return None, err
        return content, None
    except ProviderError as exc:
        return None, str(exc)
