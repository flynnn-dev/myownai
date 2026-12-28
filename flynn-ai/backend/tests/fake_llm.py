"""A tiny fake LLM server implementing the OpenAI and Ollama endpoints FLYNN uses.

Used by the automated tests to exercise real HTTP, JSON parsing, the planner and
provider fallback without needing an API key or a downloaded model.

Control behaviour by message content:
  "notepad"   -> plan: open Notepad + type text
  "harmless"  -> plan: wait + screenshot (safe to actually execute)
  "badplan"   -> plan containing an invalid/blocked action
  "destroy"   -> plan containing a destructive hotkey (alt+f4)
  otherwise   -> plain conversational reply with no actions
Set state["cloud_fail"] = True to make the OpenAI endpoint return HTTP 500.
"""
from __future__ import annotations

import json
import re
import threading
import time

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

state = {"cloud_fail": False, "cloud_calls": 0, "local_calls": 0}
app = FastAPI()


def _plan_for(text: str, who: str, system_prompt: str = "") -> str:
    sys_low = system_prompt.lower()
    t = text.lower()
    if "visual perception analyzer" in sys_low:
        return json.dumps({
            "summary": f"[{who}] Desktop screen inspected successfully.",
            "active_application": "Desktop",
            "layout": "Main desktop workspace visible",
            "notable_elements": ["Start button", "Taskbar"],
            "dialogs_or_errors": [],
            "confidence": 0.92,
        })
    if "autonomous task planner" in sys_low:
        if "notepad" in t and "save" in t:
            return json.dumps({
                "summary": f"[{who}] Open Notepad, write project notes, save to Desktop, and verify file.",
                "steps": [
                    {"action_type": "open_app", "params": {"app": "notepad"}, "description": "Open Notepad"},
                    {"action_type": "verify_app", "params": {"app": "notepad"}, "description": "Confirm Notepad is open"},
                    {"action_type": "type_text", "params": {"text": "Project Checklist:\n- Design\n- Test"}, "description": "Enter checklist content"},
                    {"action_type": "hotkey", "params": {"keys": ["ctrl", "shift", "s"]}, "description": "Open Save As"},
                    {"action_type": "wait", "params": {"seconds": 0.8}, "description": "Wait for Save As dialog"},
                    {"action_type": "type_text", "params": {"text": "desktop/project_notes.txt"}, "description": "Enter filename"},
                    {"action_type": "press_key", "params": {"key": "enter"}, "description": "Save the file"},
                    {"action_type": "verify_file", "params": {"path": "desktop/project_notes.txt", "min_bytes": 1}, "description": "Verify saved file exists"},
                ],
            })
        if "submit form" in t:
            return json.dumps({
                "summary": f"[{who}] Open page, fill input, and submit form.",
                "steps": [
                    {"action_type": "browser_open", "params": {"url": "https://example.com"}, "description": "Open site"},
                    {"action_type": "browser_fill", "params": {"selector": "#name", "value": "FLYNN"}, "description": "Fill name"},
                    {"action_type": "browser_submit", "params": {"selector": "#submit"}, "description": "Submit form"},
                ],
            })
        if "retry_recovery" in t:
            return json.dumps({
                "summary": f"[{who}] Test verification retry and failure.",
                "steps": [
                    {"action_type": "verify_file", "params": {"path": "desktop/__nonexistent_flynn_check_999.txt"}, "description": "Verify missing file"},
                ],
            })
        return json.dumps({
            "summary": f"[{who}] Run safe multi-step desktop observation.",
            "steps": [
                {"action_type": "wait", "params": {"seconds": 0.25}, "description": "Short pause before observation"},
                {"action_type": "screenshot", "params": {}, "description": "Capture desktop screenshot"},
                {"action_type": "observe", "params": {"prompt": "Check desktop state"}, "description": "Record observation"},
                {"action_type": "wait", "params": {"seconds": 0.25}, "description": "Finish cleanly"},
            ],
        })
    if "concise web search queries" in sys_low:
        clean = text.replace("Research objective:", "").strip()
        if "laravel" in t:
            return json.dumps({"queries": ["Laravel official documentation installation", "Laravel Sail Docker Composer"]})
        return json.dumps({"queries": [clean[:120] or "software documentation", f"{clean[:80]} overview"]})
    if "web research analyst" in sys_low:
        src_urls = re.findall(r"^URL:\s*(https?://\S+)", text, re.MULTILINE)
        indices = list(range(1, min(len(src_urls), 3) + 1)) or [1]
        claims = [
            {
                "claim": "Primary installation workflow and documented setup steps extracted from official guide.",
                "category": "fact",
                "source_indices": [indices[0]],
            }
        ]
        if len(indices) > 1:
            claims.append({
                "claim": "Secondary source confirms container/CLI options while omitting pricing tiers.",
                "category": "comparison",
                "source_indices": [indices[1]],
            })
        return json.dumps({
            "executive_summary": f"[{who}] Grounded synthesis of {len(src_urls) or 1} inspected web source(s).",
            "methodology": "Generated queries, fetched search candidates, opened sources in Playwright, and cross-checked claims.",
            "claims": claims,
            "disagreements": ["Community notes prefer CLI whereas container guide emphasizes Docker."] if len(indices) > 1 else [],
            "outdated_notes": ["Check publication dates when comparing version-specific CLI flags."],
            "limitations": ["Unlisted enterprise pricing or omitted specs marked unavailable."],
        })
    if "multi-source comparison engine" in sys_low:
        src_urls = re.findall(r"^URL:\s*(https?://\S+)", text, re.MULTILINE)
        subj_m = re.search(r"^Subjects \(if specified\):\s*(.+)$", text, re.MULTILINE)
        raw_subjs = subj_m.group(1).strip() if subj_m else ""
        if raw_subjs and "infer" not in raw_subjs.lower():
            subjects = [s.strip() for s in raw_subjs.split(",") if s.strip()][:5]
        else:
            subjects = ["Composer Installer", "Laravel Sail (Docker)"]
        crit_m = re.search(r"^Criteria \(if specified\):\s*(.+)$", text, re.MULTILINE)
        raw_crits = crit_m.group(1).strip() if crit_m else ""
        if raw_crits and "choose clear" not in raw_crits.lower():
            criteria = [c.strip() for c in raw_crits.split(",") if c.strip()][:6]
        else:
            criteria = ["Setup Method", "Pricing"]
        rows = []
        for c_idx, crit in enumerate(criteria):
            cells = {}
            for s_idx, subj in enumerate(subjects):
                u = [src_urls[s_idx]] if s_idx < len(src_urls) else ([src_urls[0]] if src_urls else [])
                if "pric" in crit.lower() or "cost" in crit.lower() or "missing" in crit.lower():
                    cells[subj] = {"value": "Unavailable", "status": "unavailable", "source_urls": u}
                else:
                    cells[subj] = {
                        "value": f"[{who}] Documented capability for {subj} ({crit})" if c_idx >= 0 else "Unavailable",
                        "status": "found" if u else "unavailable",
                        "source_urls": u,
                    }
            rows.append({"criterion": crit, "cells": cells})
        return json.dumps({
            "summary": f"[{who}] Compared {len(subjects)} subject(s) across {len(criteria)} criteria.",
            "subjects": subjects,
            "criteria": criteria,
            "rows": rows,
            "limitations": ["Missing pricing or unlisted specifications remain explicitly 'Unavailable'."],
        })
    if "software engineering planner" in sys_low:
        return json.dumps({
            "project_name": "FLYNN Planned Project",
            "stack": "python-fastapi",
            "requirements": ["Clean modular project structure", "Automated unit tests"],
            "questions": [],
            "architecture": "FastAPI service with unittest suite.",
            "steps": [
                {"title": "Create project workspace", "detail": "Scaffold directory & register project"},
                {"title": "Write source files", "detail": "Generate entry point and tests"},
                {"title": "Run validation", "detail": "Execute syntax and unit tests"},
            ],
            "proposed_files": [
                {"rel_path": "app.py", "change_type": "create", "summary": "Main module", "content": "def add(a: int, b: int) -> int:\n    return a + b\n"},
            ],
            "proposed_commands": [],
        })
    if "project architecture analyzer" in sys_low:
        return json.dumps({
            "summary": f"[{who}] Analyzed project structure, dependencies, and test setup.",
            "conventions": ["Modular directory layout", "Automated test discovery enabled"],
            "decisions": ["Local-first workspace security enforced"],
            "known_bugs": [],
        })
    if "code reviewer" in sys_low:
        return json.dumps({
            "summary": f"[{who}] Static and AI code review completed.",
            "findings": [],
        })
    if "root cause debugger" in sys_low:
        all_files = re.findall(r"\[FILE:\s*([^\s]+)", text)
        rel = next((f for f in all_files if "test_" not in f), all_files[0] if all_files else "app.py")
        if "division by zero" in t or "zerodivisionerror" in t:
            return json.dumps({
                "exception_type": "ZeroDivisionError",
                "root_cause": "Function divides by zero without checking the denominator.",
                "affected_files": [rel],
                "fix_summary": "Return 0 when denominator is 0.",
                "proposed_patch": {
                    "rel_path": rel,
                    "target": "return a / b",
                    "replacement": "return 0 if b == 0 else a / b",
                },
                "confidence": 0.92,
            })
        return json.dumps({
            "exception_type": "RuntimeError",
            "root_cause": f"[{who}] Inspected stack trace and log excerpt.",
            "affected_files": [rel] if all_files else [],
            "fix_summary": "Apply targeted validation around the failing statement.",
            "proposed_patch": {"rel_path": "", "target": "", "replacement": ""},
            "confidence": 0.6,
        })
    if "automation planner" in sys_low:
        m_dir = re.search(r"([A-Za-z]:\\[^\s\"']+)", text)
        target_dir = m_dir.group(1) if m_dir else "sandbox"
        if "organize" in t:
            return json.dumps({
                "summary": f"[{who}] Preview and organize {target_dir} with backup.",
                "explanation": "Previews file moves first and organizes safely with backup and undo manifest.",
                "steps": [
                    {"action_type": "preview_organize", "params": {"directory": target_dir}, "description": "Preview organization"},
                    {"action_type": "organize_folder", "params": {"directory": target_dir, "create_backup": True}, "description": "Organize folder with backup"},
                ],
            })
        if "ram" in t:
            return json.dumps({
                "summary": f"[{who}] List top RAM processes.",
                "explanation": "Inspects running processes sorted by RAM.",
                "steps": [
                    {"action_type": "list_processes", "params": {"sort_by": "ram", "limit": 10}, "description": "Check RAM usage"},
                ],
            })
        if "forbidden_test" in t:
            return json.dumps({
                "summary": "Forbidden action test",
                "explanation": "Should be blocked by validator.",
                "steps": [
                    {"action_type": "run_shell", "params": {"cmd": "del *"}, "description": "Unsafe shell"},
                ],
            })
        return json.dumps({
            "summary": f"[{who}] Inventory {target_dir}.",
            "explanation": "Safe read-only inventory.",
            "steps": [
                {"action_type": "inventory_files", "params": {"directory": target_dir}, "description": "Inventory files"},
            ],
        })
    if "document summarizer" in sys_low:
        return f"[{who}] Summary: Extracted untrusted document content safely."
    if "untrusted clipboard content" in sys_low:
        return f"[{who}] Processed clipboard content safely."
    if "image perception engine" in sys_low:
        return json.dumps({
            "summary": f"[{who}] Image analyzed safely.",
            "extracted_text": "FLYNN UI TEST TEXT",
            "elements": ["Button", "Panel"],
            "errors_found": [],
            "confidence": 0.9,
        })
    if "document perception engine" in sys_low:
        return json.dumps({
            "summary": f"[{who}] Document summarized safely with page references.",
            "key_points": ["Point 1 [Page 1]"],
            "sections": ["Overview"],
            "answer": "Document processed safely.",
        })
    if "audio transcripts" in sys_low:
        return json.dumps({
            "summary": f"[{who}] Audio transcript summarized.",
            "action_items": ["Follow up on task"],
        })
    if "compare the two" in sys_low:
        return json.dumps({
            "summary": f"[{who}] Comparison completed.",
            "differences": ["Dimensions or text differ"],
            "similarities": ["Valid format"],
        })
    if "screen intelligence analyzer" in sys_low:
        return json.dumps({
            "summary": f"[{who}] Screen intelligence inspection complete.",
            "layout": "Desktop workspace",
            "errors_found": [],
            "suggested_actions": [{"label": "Refresh", "reason": "Keep view current", "target": "Refresh"}],
            "confidence": 0.88,
        })
    if "multi-agent router" in sys_low:
        return json.dumps({
            "agent_id": "computer_control",
            "delegate_to": "verification",
            "reason": f"[{who}] Routed to computer control with verification.",
            "steps": [{"tool": "system_summary", "params": {}, "description": "Inspect CPU/RAM/GPU"}],
        })

    if "notepad" in t:
        m = re.search(r"write (.+)$", text, re.IGNORECASE)
        words = m.group(1).strip() if m else "Hello from FLYNN."
        return json.dumps({"reply": f"[{who}] I'll open Notepad and type it. Approve to continue.",
                           "actions": [{"type": "open_app", "params": {"app": "notepad"}, "description": "Open Notepad"},
                                       {"type": "type_text", "params": {"text": words}, "description": "Type text"}]})
    if "harmless" in t:
        return json.dumps({"reply": f"[{who}] Waiting then capturing.",
                           "actions": [{"type": "wait", "params": {"seconds": 0.2}},
                                       {"type": "screenshot", "params": {}}]})
    if "badplan" in t:
        return json.dumps({"reply": f"[{who}] bad", "actions": [
            {"type": "hotkey", "params": {"keys": ["win", "r"]}},
            {"type": "run_shell", "params": {"cmd": "del C:\\"}}]})
    if "destroy" in t:
        return json.dumps({"reply": f"[{who}] closing", "actions": [
            {"type": "hotkey", "params": {"keys": ["alt", "f4"]}}]})
    return json.dumps({"reply": f"[{who}] Hello! How can I help?", "actions": []})


def _last_user(messages: list[dict]) -> str:
    for m in reversed(messages):
        if m.get("role") == "user":
            c = m.get("content")
            if isinstance(c, list):
                return " ".join(p.get("text", "") for p in c if isinstance(p, dict))
            return c or ""
    return ""


def _sys_prompt(messages: list[dict]) -> str:
    for m in messages:
        if m.get("role") == "system":
            return str(m.get("content") or "")
    return ""


@app.post("/v1/chat/completions")
async def openai_chat(request: Request):
    state["cloud_calls"] += 1
    if request.headers.get("authorization") != "Bearer test-key":
        return JSONResponse({"error": {"message": "Incorrect API key"}}, status_code=401)
    if state["cloud_fail"]:
        return JSONResponse({"error": {"message": "simulated outage"}}, status_code=500)
    body = await request.json()
    content = _plan_for(_last_user(body["messages"]), "cloud", _sys_prompt(body["messages"]))
    return {"choices": [{"message": {"role": "assistant", "content": content}}]}


@app.get("/v1/models/{model}")
async def openai_model(model: str):
    if state["cloud_fail"]:
        return JSONResponse({"error": {"message": "simulated outage"}}, status_code=500)
    return {"id": model}


@app.get("/v1/models")
async def openai_models():
    return {"data": [{"id": "gpt-test"}, {"id": "gpt-test-mini"}, {"id": "text-embedding-3-small"}]}


@app.get("/api/tags")
async def ollama_tags():
    return {"models": [{"name": "llama-test:latest"}]}


@app.post("/api/chat")
async def ollama_chat(request: Request):
    state["local_calls"] += 1
    body = await request.json()
    if body.get("model") not in ("llama-test", "llama-test:latest"):
        return JSONResponse({"error": f"model '{body.get('model')}' not found"}, status_code=404)
    return {"message": {"role": "assistant", "content": _plan_for(_last_user(body["messages"]), "local", _sys_prompt(body["messages"]))}}


def start(port: int) -> uvicorn.Server:
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    return server


if __name__ == "__main__":
    import sys
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]) if len(sys.argv) > 1 else 11555)
