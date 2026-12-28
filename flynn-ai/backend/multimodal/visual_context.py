"""VisualContextExtractor: links multimodal findings to Stage 4 project files ONLY when permitted."""
from __future__ import annotations

import re
from typing import Any

from workspace.manager import workspace_manager

_FILE_REF_RE = re.compile(r"\b([A-Za-z0-9_\-./\\]+\.(?:py|ts|tsx|js|jsx|php|css|html|json|md))\b")


class VisualContextExtractor:
    def link_to_project(self, analysis: dict[str, Any], *, project_id: int | None = None) -> dict[str, Any]:
        blob = " ".join(
            [
                str(analysis.get("summary") or ""),
                str(analysis.get("extracted_text") or ""),
                " ".join(str(x) for x in (analysis.get("errors_found") or [])),
            ]
        )
        refs = sorted(set(m.group(1) for m in _FILE_REF_RE.finditer(blob)))[:12]
        if not project_id or not refs:
            return {"linked_project_id": None, "referenced_files": refs, "matched_files": []}
        proj = workspace_manager.get_project(project_id)
        if not proj:
            return {"linked_project_id": None, "referenced_files": refs, "matched_files": []}
        tree = workspace_manager.list_files(project_id)
        all_paths = {f["rel_path"].replace("\\", "/") for f in tree.get("files", [])}
        matched = [r for r in refs if r.replace("\\", "/") in all_paths or any(p.endswith("/" + r.replace("\\", "/")) for p in all_paths)]
        return {
            "linked_project_id": project_id,
            "project_name": proj.get("name"),
            "referenced_files": refs,
            "matched_files": matched[:10],
        }


visual_context_extractor = VisualContextExtractor()
