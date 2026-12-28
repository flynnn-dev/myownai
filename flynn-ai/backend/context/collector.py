"""ContextCollector: gathers permitted live context signals across FLYNN Stages 1-5."""
from __future__ import annotations

from typing import Any

from browser.browser_manager import browser_manager
from computer import windows
from context.permission_manager import context_permissions
from database import db
from memory.conversation import conversations
from memory.settings import settings_store
from workspace.manager import workspace_manager


class ContextCollector:
    def collect(
        self,
        *,
        conversation_id: int | None = None,
        project_id: int | None = None,
    ) -> dict[str, Any]:
        pol = context_permissions.policy()
        if not pol["enabled"]:
            return {"enabled": False, "items": [], "candidates": {}}

        items: list[dict[str, Any]] = []
        candidates: dict[str, Any] = {"projects": [], "tasks": [], "browser_url": None, "active_app": None}

        # 1. Conversation history
        if conversation_id:
            msgs = conversations.get_messages(conversation_id, limit=6)
            for m in msgs:
                items.append({
                    "source": "conversation",
                    "key": f"msg_{m['id']}",
                    "text": f"{m['role']}: {context_permissions.sanitize(m['content'], 260)}",
                    "recency": 0.9,
                })

        # 2. Active Windows app
        if pol["share_active_app"]:
            try:
                win = windows.identify_window()
                if win and not win.get("is_dashboard"):
                    candidates["active_app"] = win.get("title") or win.get("process")
                    items.append({
                        "source": "active_app",
                        "key": "active_window",
                        "text": f"Active window: {context_permissions.sanitize(win.get('title', ''), 120)} ({win.get('process', '')})",
                        "recency": 0.95,
                    })
            except Exception:
                pass

        # 3. Managed Playwright browser
        if pol["share_browser"]:
            try:
                bst = browser_manager.status()
                if bst.get("open") and bst.get("url"):
                    candidates["browser_url"] = bst.get("url")
                    items.append({
                        "source": "browser",
                        "key": "browser_page",
                        "text": f"Browser page: {context_permissions.sanitize(bst.get('title', ''), 100)} ({bst.get('url')})",
                        "recency": 0.85,
                    })
            except Exception:
                pass

        # 4. Registered projects
        if pol["share_project"]:
            try:
                projs = workspace_manager.list_projects()[:10]
                candidates["projects"] = [{"id": p["id"], "name": p["name"], "framework": p.get("framework")} for p in projs]
                if project_id:
                    target = next((p for p in projs if p["id"] == project_id), None)
                    if target:
                        items.append({
                            "source": "project",
                            "key": f"project_{target['id']}",
                            "text": f"Active project #{target['id']}: {target['name']} ({target.get('language')}/{target.get('framework')})",
                            "recency": 1.0,
                        })
                elif len(projs) == 1:
                    p = projs[0]
                    items.append({
                        "source": "project",
                        "key": f"project_{p['id']}",
                        "text": f"Project #{p['id']}: {p['name']} ({p.get('language')}/{p.get('framework')})",
                        "recency": 0.75,
                    })
            except Exception:
                pass

        # 5. Recent tasks (Stage 2/5)
        recent_tasks = db.query("SELECT id, instruction, status FROM tasks ORDER BY id DESC LIMIT 3")
        for rt in recent_tasks:
            candidates["tasks"].append({"kind": "task", "id": rt["id"], "status": rt["status"], "title": rt["instruction"][:80]})
            items.append({
                "source": "task",
                "key": f"task_{rt['id']}",
                "text": f"Recent Task #{rt['id']} [{rt['status']}]: {context_permissions.sanitize(rt['instruction'], 120)}",
                "recency": 0.65,
            })

        recent_auto = db.query("SELECT id, instruction, status FROM automation_tasks ORDER BY id DESC LIMIT 3")
        for ra in recent_auto:
            candidates["tasks"].append({"kind": "automation", "id": ra["id"], "status": ra["status"], "title": ra["instruction"][:80]})
            items.append({
                "source": "automation",
                "key": f"auto_{ra['id']}",
                "text": f"Automation #{ra['id']} [{ra['status']}]: {context_permissions.sanitize(ra['instruction'], 120)}",
                "recency": 0.68,
            })

        # 6. Approved user preferences
        prefs = settings_store.get_preferences()
        if prefs.get("user_name"):
            items.append({"source": "preference", "key": "user_name", "text": f"User name: {prefs['user_name']}", "recency": 0.5})
        if prefs.get("default_save_dir"):
            items.append({"source": "preference", "key": "save_dir", "text": f"Default save folder: {prefs['default_save_dir']}", "recency": 0.45})

        return {"enabled": True, "items": items, "candidates": candidates}


context_collector = ContextCollector()
