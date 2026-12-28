"""Orchestrates Stage 3 research & multi-source comparison workflows with WebSocket progress."""
from __future__ import annotations

import asyncio
import json
import logging
import threading
from typing import Any

from agent.task_manager import ws_hub
from ai.provider import ProviderManager
from config import config
from database import db, utcnow
from memory.settings import settings_store
from research import report_generator, research_analyzer, search_engine, source_collector

log = logging.getLogger("flynn.research.manager")


def _parse_task(row: dict | None) -> dict | None:
    if not row:
        return None
    out = dict(row)
    for field, target in (("queries_json", "queries"), ("analysis_json", "analysis"), ("comparison_json", "comparison")):
        raw = out.pop(field, None)
        try:
            out[target] = json.loads(raw) if raw else ([] if target == "queries" else {})
        except (TypeError, json.JSONDecodeError):
            out[target] = [] if target == "queries" else {}
    return out


def _parse_source(row: dict) -> dict:
    out = dict(row)
    for field, target in (("headings_json", "headings"), ("tables_json", "tables"), ("links_json", "links")):
        raw = out.pop(field, "[]")
        try:
            out[target] = json.loads(raw) if raw else []
        except (TypeError, json.JSONDecodeError):
            out[target] = []
    return out


class ResearchManager:
    def __init__(self) -> None:
        self._cancel_flags: dict[int, threading.Event] = {}
        self._lock = threading.Lock()
        self._active_tasks: dict[int, asyncio.Task] = {}

    def _emit(self, event: str, task_id: int) -> None:
        task = self.get_task(task_id)
        ws_hub.broadcast_sync(event, {"research_task": task})

    def get_task(self, task_id: int) -> dict | None:
        row = db.query_one("SELECT * FROM research_tasks WHERE id=?", (task_id,))
        task = _parse_task(row)
        if not task:
            return None
        task["sources"] = self.get_sources(task_id)
        task["reports"] = db.query(
            "SELECT id, research_task_id, title, format, file_path, created_at FROM research_reports WHERE research_task_id=? ORDER BY id DESC",
            (task_id,),
        )
        return task

    def get_sources(self, task_id: int) -> list[dict]:
        rows = db.query("SELECT * FROM research_sources WHERE research_task_id=? ORDER BY id", (task_id,))
        return [_parse_source(r) for r in rows]

    def list_tasks(self, limit: int = 25) -> list[dict]:
        ids = [r["id"] for r in db.query("SELECT id FROM research_tasks ORDER BY id DESC LIMIT ?", (limit,))]
        return [t for t in (self.get_task(i) for i in ids) if t]

    def cancel_task(self, task_id: int) -> dict:
        task = self.get_task(task_id)
        if not task:
            raise KeyError(f"Research task #{task_id} not found.")
        flag = self._cancel_flags.get(task_id)
        if flag:
            flag.set()
        bg = self._active_tasks.get(task_id)
        if bg and not bg.done():
            bg.cancel()
        if task["status"] not in ("COMPLETED", "FAILED", "CANCELLED"):
            db.execute(
                "UPDATE research_tasks SET status='CANCELLED', error='Cancelled by user', updated_at=? WHERE id=?",
                (utcnow(), task_id),
            )
            db.audit("research_cancelled", research_task_id=task_id)
            self._emit("research_updated", task_id)
        return self.get_task(task_id)  # type: ignore[return-value]

    async def start_research(
        self,
        manager: ProviderManager | None,
        *,
        objective: str,
        mode: str = "research",
        subjects: list[str] | None = None,
        criteria: list[str] | None = None,
        urls: list[str] | None = None,
        conversation_id: int | None = None,
        max_sources: int = 5,
        background: bool = True,
        allow_private: bool | None = None,
        use_browser: bool = True,
    ) -> dict:
        now = utcnow()
        settings = settings_store.get_settings()
        provider = search_engine.resolve_provider(settings.get("search_provider", "auto"))
        cur = db.execute(
            "INSERT INTO research_tasks(conversation_id, objective, mode, status, search_provider, created_at, updated_at) "
            "VALUES (?, ?, ?, 'PLANNING', ?, ?, ?)",
            (conversation_id, objective[:2000], mode, provider, now, now),
        )
        task_id = int(cur.lastrowid)
        cancel_ev = threading.Event()
        self._cancel_flags[task_id] = cancel_ev
        db.audit("research_started", research_task_id=task_id, mode=mode, provider=provider)
        self._emit("research_updated", task_id)

        coro = self._run_pipeline(
            task_id,
            manager,
            objective=objective,
            mode=mode,
            subjects=subjects,
            criteria=criteria,
            explicit_urls=urls,
            max_sources=max_sources,
            cancel_ev=cancel_ev,
            allow_private=allow_private,
            use_browser=use_browser,
        )
        if background:
            t = asyncio.create_task(coro)
            self._active_tasks[task_id] = t
            return self.get_task(task_id)  # type: ignore[return-value]
        await coro
        return self.get_task(task_id)  # type: ignore[return-value]

    async def _run_pipeline(
        self,
        task_id: int,
        manager: ProviderManager | None,
        *,
        objective: str,
        mode: str,
        subjects: list[str] | None,
        criteria: list[str] | None,
        explicit_urls: list[str] | None,
        max_sources: int,
        cancel_ev: threading.Event,
        allow_private: bool | None,
        use_browser: bool,
    ) -> None:
        settings = settings_store.get_settings()
        allowed_domains = settings.get("browser_allowed_domains") or list(config.browser_allowed_domains)
        headless = bool(settings.get("browser_headless", config.browser_headless))
        pref_provider = settings.get("search_provider", "auto")

        try:
            # 1. Plan & generate search queries
            if explicit_urls:
                queries = []
                candidates = [{"url": u, "title": u, "snippet": ""} for u in explicit_urls]
                used_provider = "direct_urls"
                search_notes = []
            else:
                db.execute("UPDATE research_tasks SET status='SEARCHING', updated_at=? WHERE id=?", (utcnow(), task_id))
                self._emit("research_updated", task_id)
                queries = await search_engine.generate_search_queries(manager, objective)
                if mode == "compare" and subjects:
                    queries = [f"{s} features pricing documentation" for s in subjects[:4]] or queries
                db.execute(
                    "UPDATE research_tasks SET queries_json=?, updated_at=? WHERE id=?",
                    (json.dumps(queries), utcnow(), task_id),
                )

                candidates = []
                used_provider = search_engine.resolve_provider(pref_provider)
                search_notes = []
                for q in queries:
                    if cancel_ev.is_set():
                        raise asyncio.CancelledError()
                    sr = await search_engine.search_web(q, preferred_provider=pref_provider, max_results=5)
                    used_provider = sr["provider"]
                    if sr.get("note") and sr["note"] not in search_notes:
                        search_notes.append(sr["note"])
                    candidates.extend(sr["results"])

            if cancel_ev.is_set():
                raise asyncio.CancelledError()

            # 2. Collect & extract sources via Playwright
            db.execute(
                "UPDATE research_tasks SET status='COLLECTING', search_provider=?, updated_at=? WHERE id=?",
                (used_provider, utcnow(), task_id),
            )
            self._emit("research_updated", task_id)

            coll = await asyncio.to_thread(
                source_collector.collect_sources,
                candidates,
                allowed_domains=allowed_domains,
                allow_private=allow_private,
                max_sources=max_sources,
                use_browser=use_browser,
                headless=headless,
                cancel_check=cancel_ev.is_set,
            )
            sources = coll["sources"]
            skipped = coll["skipped"]
            for sk in skipped[:5]:
                search_notes.append(f"Skipped {sk['url']}: {sk['reason']}")

            with db.transaction():
                for s in sources:
                    db.execute(
                        "INSERT INTO research_sources(research_task_id, url, normalized_url, title, domain, source_type, "
                        "reliability_note, author, published_at, snippet, content_excerpt, headings_json, tables_json, "
                        "links_json, accessed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            task_id,
                            s["url"],
                            s["normalized_url"],
                            s["title"],
                            s["domain"],
                            s["source_type"],
                            s["reliability_note"],
                            s.get("author"),
                            s.get("published_at"),
                            s.get("snippet", ""),
                            s.get("content_excerpt", ""),
                            json.dumps(s.get("headings", [])),
                            json.dumps(s.get("tables", [])),
                            json.dumps(s.get("links", [])),
                            s["accessed_at"],
                        ),
                    )
            self._emit("research_updated", task_id)

            if cancel_ev.is_set():
                raise asyncio.CancelledError()

            # 3. Analyze & (when comparing) generate comparison matrix
            db.execute("UPDATE research_tasks SET status='ANALYZING', updated_at=? WHERE id=?", (utcnow(), task_id))
            self._emit("research_updated", task_id)

            analysis = await research_analyzer.analyze_research(
                manager, objective=objective, sources=sources, extra_notes=search_notes
            )
            comparison: dict[str, Any] = {}
            if mode == "compare" or "compare" in objective.lower():
                comparison = await research_analyzer.compare_entities(
                    manager,
                    objective=objective,
                    subjects=subjects,
                    criteria=criteria,
                    sources=sources,
                    extra_notes=search_notes,
                )

            task_snapshot = {
                "id": task_id,
                "objective": objective,
                "search_provider": used_provider,
                "summary": analysis.get("executive_summary", ""),
                "analysis": analysis,
                "comparison": comparison,
                "limitations": "; ".join(analysis.get("limitations") or []),
                "updated_at": utcnow(),
            }
            report_md = report_generator.build_markdown_report(task_snapshot, sources)
            report_html = report_generator.build_html_report(task_snapshot, sources)

            db.execute(
                "UPDATE research_tasks SET status='COMPLETED', summary=?, analysis_json=?, comparison_json=?, "
                "limitations=?, report_markdown=?, report_html=?, updated_at=? WHERE id=?",
                (
                    analysis.get("executive_summary", "")[:2000],
                    json.dumps(analysis),
                    json.dumps(comparison),
                    "\n".join(analysis.get("limitations") or [])[:2000],
                    report_md,
                    report_html,
                    utcnow(),
                    task_id,
                ),
            )
            db.audit("research_completed", research_task_id=task_id, source_count=len(sources))
            self._emit("research_finished", task_id)

        except asyncio.CancelledError:
            db.execute(
                "UPDATE research_tasks SET status='CANCELLED', error='Cancelled by user', updated_at=? WHERE id=?",
                (utcnow(), task_id),
            )
            self._emit("research_updated", task_id)
        except Exception as exc:
            log.exception("Research task %s failed", task_id)
            db.execute(
                "UPDATE research_tasks SET status='FAILED', error=?, updated_at=? WHERE id=?",
                (str(exc)[:600], utcnow(), task_id),
            )
            db.audit("research_failed", research_task_id=task_id, error=str(exc))
            self._emit("research_updated", task_id)
        finally:
            self._cancel_flags.pop(task_id, None)
            self._active_tasks.pop(task_id, None)


research_manager = ResearchManager()
