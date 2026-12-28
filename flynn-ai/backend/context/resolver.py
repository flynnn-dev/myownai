"""ContextResolver: resolves contextual references and detects ambiguity instead of guessing."""
from __future__ import annotations

import re
from typing import Any

_PROJECT_REF_RE = re.compile(r"\b(the project|this project|my project|that repo|the codebase|errors in it)\b", re.IGNORECASE)
_PAGE_REF_RE = re.compile(r"\b(this page|that page|the website|current tab|this url)\b", re.IGNORECASE)
_TASK_REF_RE = re.compile(r"\b(the last task|that task|previous task|last automation)\b", re.IGNORECASE)
_SCREEN_REF_RE = re.compile(r"\b(on my screen|this error|this window|this dashboard|find the .* button)\b", re.IGNORECASE)


class ContextResolver:
    def resolve(
        self,
        query: str,
        collected: dict[str, Any],
        *,
        explicit_project_id: int | None = None,
    ) -> dict[str, Any]:
        cands = collected.get("candidates") or {}
        projects = cands.get("projects") or []
        tasks = cands.get("tasks") or []
        references: list[str] = []
        active_project_id = explicit_project_id
        ambiguous = False
        clarification: str | None = None

        if _PROJECT_REF_RE.search(query or ""):
            references.append("project")
            if active_project_id is None:
                if len(projects) == 1:
                    active_project_id = projects[0]["id"]
                elif len(projects) > 1:
                    ambiguous = True
                    names = ", ".join(f"{p['name']} (#{p['id']})" for p in projects[:5])
                    clarification = f"Which project did you mean? Available projects: {names}."
                else:
                    ambiguous = True
                    clarification = "No registered project is active yet. Which project folder should I inspect?"

        if _PAGE_REF_RE.search(query or ""):
            references.append("browser_page")
            if not cands.get("browser_url"):
                references.append("browser_page_unavailable")

        if _TASK_REF_RE.search(query or "") and tasks:
            references.append(f"last_task:{tasks[0]['kind']}:{tasks[0]['id']}")

        if _SCREEN_REF_RE.search(query or ""):
            references.append("screen")

        return {
            "references": references,
            "active_project_id": active_project_id,
            "browser_url": cands.get("browser_url"),
            "active_app": cands.get("active_app"),
            "ambiguous": ambiguous,
            "clarification_question": clarification,
        }


context_resolver = ContextResolver()
