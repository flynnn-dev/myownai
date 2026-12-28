"""Project architecture analyzer combining workspace scanner, Git metadata & AI summary."""
from __future__ import annotations

from typing import Any

from ai.planner import parse_model_output
from ai.provider import ChatMessage, ProviderError, ProviderManager
from database import db
from developer import project_memory
from git.repository_manager import get_status as git_status
from testing.test_manager import detect_frameworks as detect_test_frameworks
from workspace.manager import workspace_manager

_ANALYZE_PROMPT = """You are FLYNN's Project Architecture Analyzer.
Given the scanned metadata of a software project, produce a concise engineering summary.
Do NOT invent files or dependencies that are not listed.

Return ONLY valid JSON:
{
  "summary": "<2-3 sentence architecture overview>",
  "conventions": ["<observed naming/structure convention>"],
  "decisions": ["<observed stack/tooling decision>"],
  "known_bugs": []
}"""


async def analyze_project(manager: ProviderManager | None, project_id: int) -> dict[str, Any]:
    proj = workspace_manager.get_project(project_id)
    root = workspace_manager.project_root(project_id)
    scan = workspace_manager.refresh_index(project_id)
    git_info = git_status(project_id)
    test_frameworks = detect_test_frameworks(root)

    summary = (
        f"{proj['name']} is a {scan['primary_language']} project "
        f"({', '.join(scan['frameworks']) if scan['frameworks'] else 'no framework detected'}) "
        f"with {scan['file_count']} indexed source/config file(s)."
    )
    conventions = []
    if "src" in scan["top_dirs"]:
        conventions.append("Source files organized under src/.")
    if "tests" in scan["top_dirs"]:
        conventions.append("Tests located under tests/.")
    if test_frameworks:
        conventions.append(f"Detected test runner(s): {', '.join(test_frameworks)}.")
    decisions = [f"Primary stack: {scan['primary_language']} / {scan['primary_framework']}."]

    if manager is not None:
        user_msg = (
            f"Project: {proj['name']}\n"
            f"Languages: {scan['languages']}\n"
            f"Frameworks: {scan['frameworks']}\n"
            f"Top directories: {scan['top_dirs']}\n"
            f"Entry points: {scan['entry_points']}\n"
            f"Config files: {scan['config_files']}\n"
            f"Scripts: {scan['scripts']}\n"
            f"Test frameworks: {test_frameworks}\n"
            f"Git branch: {git_info.get('branch')}"
        )
        messages: list[ChatMessage] = [
            {"role": "system", "content": _ANALYZE_PROMPT},
            {"role": "user", "content": user_msg},
        ]
        try:
            res = await manager.complete(messages, json_mode=True)
            data, ok = parse_model_output(res.text)
            if ok and isinstance(data, dict):
                if data.get("summary"):
                    summary = str(data["summary"]).strip()
                if isinstance(data.get("conventions"), list) and data["conventions"]:
                    conventions = [str(c) for c in data["conventions"][:8]]
                if isinstance(data.get("decisions"), list) and data["decisions"]:
                    decisions = [str(d) for d in data["decisions"][:8]]
        except ProviderError:
            pass

    arch = project_memory.save_architecture(
        project_id,
        {
            "summary": summary,
            "languages": scan["languages"],
            "frameworks": scan["frameworks"],
            "dependencies": scan["dependencies"],
            "entry_points": scan["entry_points"],
            "config_files": scan["config_files"],
            "folder_structure": scan["top_dirs"],
            "conventions": conventions,
            "decisions": decisions,
            "known_bugs": [],
        },
    )
    db.audit("dev_project_analyzed", project_id=project_id, files=scan["file_count"])
    return {
        "project": workspace_manager.get_project(project_id),
        "architecture": arch,
        "scan": {k: v for k, v in scan.items() if k != "files_index"},
        "test_frameworks": test_frameworks,
        "git": git_info,
    }
