"""Static + optional AI code reviewer categorizing findings into CRITICAL..INFORMATIONAL."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from ai.planner import parse_model_output
from ai.provider import ChatMessage, ProviderError, ProviderManager
from database import db
from workspace.file_reader import read_file
from workspace.manager import workspace_manager
from workspace.permission_manager import is_secret_path
from workspace.workspace_scanner import IGNORED_DIRS

SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFORMATIONAL")

_RULES: list[tuple[str, str, re.Pattern[str], str, str, str, float]] = [
    (
        "CRITICAL",
        "Potential hardcoded credential or API key detected.",
        re.compile(r"(?i)(?:sk-[A-Za-z0-9_\-]{20,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|(?:password|api_key|secret)\s*=\s*['\"][^'\"\s]{8,}['\"])"),
        "Hardcoded secrets can leak via version control or logs.",
        "Move the credential into an environment variable loaded from .env (kept out of Git).",
        "high",
        0.92,
    ),
    (
        "HIGH",
        "Dynamic code execution using eval() or exec() detected.",
        re.compile(r"\b(?:eval|exec)\s*\("),
        "Untrusted input passed to eval/exec enables arbitrary code execution.",
        "Replace with safe parsing (e.g., ast.literal_eval, json.loads, or explicit dispatch).",
        "high",
        0.9,
    ),
    (
        "HIGH",
        "Subprocess invocation with shell=True detected.",
        re.compile(r"shell\s*=\s*True"),
        "shell=True exposes the call to command injection if any argument contains untrusted text.",
        "Pass an argv list with shell=False.",
        "high",
        0.95,
    ),
    (
        "HIGH",
        "Unsafe raw HTML injection via dangerouslySetInnerHTML detected.",
        re.compile(r"dangerouslySetInnerHTML"),
        "Rendering unsanitized HTML introduces Cross-Site Scripting (XSS) risk.",
        "Render structured JSX elements or sanitize input strictly before rendering.",
        "medium",
        0.88,
    ),
    (
        "MEDIUM",
        "Bare except clause catches all exceptions including KeyboardInterrupt/SystemExit.",
        re.compile(r"^\s*except\s*:\s*$"),
        "Can silently mask bugs, syntax errors, and shutdown signals.",
        "Catch specific exception classes (e.g., except ValueError as exc:) and log appropriately.",
        "high",
        0.85,
    ),
    (
        "MEDIUM",
        "Possible SQL string interpolation detected.",
        re.compile(r"(?i)(?:execute|query)\s*\(\s*f['\"](?:SELECT|INSERT|UPDATE|DELETE)\b"),
        "Interpolating variables directly into SQL strings risks SQL injection.",
        "Use parameterized queries with placeholders (? or %s).",
        "medium",
        0.78,
    ),
    (
        "INFORMATIONAL",
        "Pending TODO/FIXME note found in source.",
        re.compile(r"\b(?:TODO|FIXME|HACK)\b"),
        "Indicates deferred work or a known shortcut.",
        "Resolve the item or track it as an explicit development task.",
        "high",
        0.9,
    ),
]


_REVIEW_PROMPT = """You are FLYNN's Code Reviewer.
Review ONLY the provided file excerpts. Do NOT invent vulnerabilities or reference nonexistent files.
Return ONLY valid JSON:
{
  "summary": "<1-2 sentence review summary>",
  "findings": [
    {
      "file": "<relative path>",
      "line": 1,
      "severity": "CRITICAL|HIGH|MEDIUM|LOW|INFORMATIONAL",
      "problem": "<concise issue>",
      "impact": "<why it matters>",
      "suggestion": "<specific fix>",
      "confidence": 0.75
    }
  ]
}"""


def _collect_review_files(root: Path, rel_paths: list[str] | None = None, limit: int = 20) -> list[str]:
    if rel_paths:
        return [p for p in rel_paths if not is_secret_path(p)][:limit]
    exts = {".py", ".ts", ".tsx", ".js", ".jsx", ".php", ".cs", ".go", ".java"}
    out: list[str] = []
    for cur_root, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        for fname in sorted(filenames):
            if len(out) >= limit:
                return out
            if Path(fname).suffix.lower() not in exts:
                continue
            rel = str((Path(cur_root) / fname).relative_to(root)).replace("\\", "/")
            if not is_secret_path(rel):
                out.append(rel)
    return out


async def review_project(
    manager: ProviderManager | None,
    project_id: int,
    *,
    rel_paths: list[str] | None = None,
    use_ai: bool = True,
) -> dict[str, Any]:
    root = workspace_manager.project_root(project_id)
    files = _collect_review_files(root, rel_paths=rel_paths)
    findings: list[dict[str, Any]] = []
    excerpts: list[str] = []

    for rel in files:
        try:
            fdata = read_file(root, rel, start_line=1, end_line=400, redact=False)
        except Exception:
            continue
        lines = fdata["content"].splitlines()
        for idx, line in enumerate(lines, start=1):
            for sev, problem, pat, impact, suggestion, _c_label, conf in _RULES:
                if pat.search(line):
                    findings.append({
                        "file": rel,
                        "line": idx,
                        "severity": sev,
                        "problem": problem,
                        "impact": impact,
                        "suggestion": suggestion,
                        "confidence": conf,
                    })
        if len(lines) > 350:
            findings.append({
                "file": rel,
                "line": 1,
                "severity": "LOW",
                "problem": f"Large source file ({len(lines)} lines).",
                "impact": "Reduces maintainability and makes targeted edits harder.",
                "suggestion": "Consider splitting cohesive logic into smaller focused modules.",
                "confidence": 0.7,
            })
        excerpts.append(f"[FILE: {rel}]\n{fdata['content'][:1600]}")

    summary = f"Reviewed {len(files)} file(s): {len(findings)} finding(s) detected."
    if use_ai and manager is not None and excerpts:
        messages: list[ChatMessage] = [
            {"role": "system", "content": _REVIEW_PROMPT},
            {"role": "user", "content": "\n\n".join(excerpts[:6])},
        ]
        try:
            res = await manager.complete(messages, json_mode=True)
            data, ok = parse_model_output(res.text)
            if ok and isinstance(data, dict):
                if data.get("summary"):
                    summary = str(data["summary"])
                for item in (data.get("findings") or [])[:10]:
                    if not isinstance(item, dict):
                        continue
                    f_rel = str(item.get("file") or "").strip()
                    sev = str(item.get("severity") or "INFORMATIONAL").upper()
                    if sev not in SEVERITIES:
                        sev = "INFORMATIONAL"
                    if f_rel in files and item.get("problem"):
                        findings.append({
                            "file": f_rel,
                            "line": int(item.get("line") or 1),
                            "severity": sev,
                            "problem": str(item["problem"]),
                            "impact": str(item.get("impact") or ""),
                            "suggestion": str(item.get("suggestion") or ""),
                            "confidence": float(item.get("confidence") or 0.65),
                        })
        except ProviderError:
            pass

    sev_rank = {s: i for i, s in enumerate(SEVERITIES)}
    findings.sort(key=lambda f: (sev_rank.get(f["severity"], 9), f["file"], f["line"]))
    counts = {s: sum(1 for f in findings if f["severity"] == s) for s in SEVERITIES}
    db.audit("dev_code_review", project_id=project_id, files=len(files), findings=len(findings))
    return {
        "project_id": project_id,
        "files_reviewed": files,
        "summary": summary,
        "counts": counts,
        "findings": findings,
    }
