"""Technical documentation generator grounded in actual scanned project structure."""
from __future__ import annotations

from workspace.manager import workspace_manager
from workspace.workspace_scanner import scan_workspace


def generate_readme(project_id: int, *, write: bool = False) -> dict:
    proj = workspace_manager.get_project(project_id)
    root = workspace_manager.project_root(project_id)
    scan = scan_workspace(root)

    lines = [
        f"# {proj['name']}",
        "",
        proj.get("description") or f"{proj['name']} software project.",
        "",
        "## Detected Stack",
        f"- **Primary Language:** {scan['primary_language']}",
        f"- **Frameworks:** {', '.join(scan['frameworks']) if scan['frameworks'] else 'None detected'}",
        f"- **Entry Points:** {', '.join(f'`{e}`' for e in scan['entry_points']) if scan['entry_points'] else 'N/A'}",
        "",
        "## Top-Level Structure",
    ]
    for d in scan["top_dirs"]:
        lines.append(f"- `{d}/`")
    lines.extend(["", "## Available Scripts"])
    if scan["scripts"]:
        for s in scan["scripts"]:
            lines.append(f"- `npm run {s}`")
    else:
        lines.append("- No npm scripts detected.")
    lines.append("")
    content = "\n".join(lines)

    res = {"rel_path": "README.md", "content": content, "written": False}
    if write:
        workspace_manager.create_file(project_id, "README.md", content, overwrite=True)
        res["written"] = True
    return res
