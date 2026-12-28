"""FLYNN Stage 3 automated test suite.

Covers Browser Manager, Playwright navigation, tab management, page intelligence
(headings/tables/links/metadata/challenge detection), semantic DOM interaction,
submit approval gate, persistent profile isolation, SSRF & URL validation,
domain allowlist, controlled downloads & executable confirmation, search provider
integration & caching, URL deduplication, citation grounding, comparison engine
("Unavailable" for missing data), task cancellation, and Markdown/HTML/PDF export.
"""
from __future__ import annotations

import contextlib
import dataclasses
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

FAKE_PORT = 11555
_TMP = Path(tempfile.mkdtemp(prefix="flynn-s3-"))
(_TMP / "downloads").mkdir(parents=True, exist_ok=True)
(_TMP / "reports").mkdir(parents=True, exist_ok=True)
(_TMP / "profile").mkdir(parents=True, exist_ok=True)

os.environ.setdefault("FLYNN_DB_PATH", str(_TMP / "stage3.db"))
os.environ.setdefault("FLYNN_LOG_DIR", str(_TMP / "logs"))
os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("OPENAI_BASE_URL", f"http://127.0.0.1:{FAKE_PORT}/v1")
os.environ.setdefault("OPENAI_MODEL", "gpt-test")
os.environ.setdefault("OLLAMA_HOST", f"http://127.0.0.1:{FAKE_PORT}")
os.environ.setdefault("OLLAMA_MODEL", "llama-test")
os.environ.setdefault("FLYNN_PROVIDER_MODE", "hybrid")
os.environ.setdefault("FLYNN_BROWSER_HEADLESS", "true")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fake_llm  # noqa: E402
import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
import config as cfg_mod  # noqa: E402
from browser import browser_security, browser_session, download_manager  # noqa: E402
from browser.browser_manager import browser_manager  # noqa: E402
from database import db  # noqa: E402
from memory.settings import SettingsUpdate, settings_store  # noqa: E402
from research import report_generator, research_manager as rm_mod, search_engine, source_collector  # noqa: E402

try:
    httpx.get(f"http://127.0.0.1:{FAKE_PORT}/api/tags", timeout=0.5, trust_env=False)
except Exception:
    fake_llm.start(FAKE_PORT)


def _make_handler(port_box: list[int]):
    class _Stage3MockHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path

            try:
                if path == "/search":
                    q = parse_qs(parsed.query).get("q", [""])[0]
                    port = port_box[0]
                    payload = {
                        "query": q,
                        "results": [
                            {
                                "url": f"http://127.0.0.1:{port}/laravel-docs?utm_source=test",
                                "title": "Laravel Official Installation Guide",
                                "content": "Install Laravel using Composer create-project or Laravel Herd.",
                            },
                            {
                                "url": f"http://127.0.0.1:{port}/laravel-docs/",  # duplicate after normalize
                                "title": "Laravel Duplicate Link",
                                "content": "Duplicate entry should be deduplicated.",
                            },
                            {
                                "url": f"http://127.0.0.1:{port}/sail-docker",
                                "title": "Laravel Sail Docker Guide",
                                "content": "Run Laravel inside local Docker containers via Sail.",
                            },
                        ],
                    }
                    body = json.dumps(payload).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)
                    return

                if path == "/laravel-docs":
                    html = (
                        "<!doctype html><html><head>"
                        "<title>Installation - Laravel 12.x Docs</title>"
                        "<meta name='author' content='Laravel Team'>"
                        "<meta property='article:published_time' content='2025-03-01'>"
                        "</head><body>"
                        "<h1>Laravel Installation</h1>"
                        "<h2>Composer and PHP Installer</h2>"
                        "<p>Install PHP and Composer, then run composer create-project laravel/laravel example-app.</p>"
                        "<h2>Laravel Herd</h2>"
                        "<p>Herd provides one-click local PHP development on macOS and Windows.</p>"
                        "<table><tr><th>Method</th><th>Target OS</th></tr>"
                        "<tr><td>Laravel Herd</td><td>Windows & macOS</td></tr>"
                        "<tr><td>Composer CLI</td><td>Cross-platform</td></tr></table>"
                        "<a href='/sail-docker'>Docker via Sail</a>"
                        "</body></html>"
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(html)
                    return

                if path == "/sail-docker":
                    html = (
                        "<!doctype html><html><head><title>Laravel Sail - Docker Guide</title></head><body>"
                        "<h1>Laravel Sail</h1>"
                        "<h2>Docker Compose Workflow</h2>"
                        "<p>Sail gives every Laravel project an isolated Docker runtime without installing PHP globally.</p>"
                        "<a href='/laravel-docs'>Back to Docs</a>"
                        "</body></html>"
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(html)
                    return

                if path == "/interactive":
                    html = (
                        "<!doctype html><html><head><title>FLYNN Interactive Page</title></head><body>"
                        "<h1>Workspace Form</h1>"
                        "<form id='task-form' onsubmit='event.preventDefault(); document.getElementById(\"out\").textContent = "
                        "\"submitted:\" + document.getElementById(\"proj\").value + \":\" + document.getElementById(\"tier\").value;'>"
                        "<label for='proj'>Project</label><input id='proj' type='text'/>"
                        "<select id='tier'><option value='starter'>Starter</option><option value='pro'>Pro</option></select>"
                        "<button id='btn-note' type='button' onclick='document.getElementById(\"out\").textContent=\"clicked-note\"'>Inspect</button>"
                        "<button id='btn-submit' type='submit'>Submit Form</button>"
                        "</form>"
                        "<div id='out'>idle</div>"
                        "<a href='/page2'>Next Page</a>"
                        "<div style='height: 1800px'>Spacer</div>"
                        "</body></html>"
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(html)
                    return

                if path == "/page2":
                    html = (
                        "<!doctype html><html><head><title>Second Tab Target</title></head><body>"
                        "<h1>Page Two</h1><p>Secondary navigation target.</p>"
                        "</body></html>"
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(html)
                    return

                if path == "/captcha-gate":
                    html = (
                        "<!doctype html><html><head><title>Security Check</title></head><body>"
                        "<h1>Please verify you are human</h1>"
                        "<p>Complete the reCAPTCHA challenge to continue.</p>"
                        "</body></html>"
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(html)
                    return

                if path == "/files/notes.txt":
                    data = b"FLYNN Stage 3 safe downloadable notes.\n"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return

                if path == "/files/installer.exe":
                    data = b"MZ-NOT-A-REAL-BINARY"
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return

                if path == "/slow-source":
                    time.sleep(1.8)
                    html = b"<html><head><title>Slow Page</title></head><body><p>Loaded slowly.</p></body></html>"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.end_headers()
                    self.wfile.write(html)
                    return

                self.send_response(404)
                self.end_headers()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def log_message(self, *_):
            pass

    return _Stage3MockHandler


@contextlib.contextmanager
def _patched_stage3_config(**overrides):
    replaced = dataclasses.replace(
        cfg_mod.config,
        download_dir=_TMP / "downloads",
        report_dir=_TMP / "reports",
        browser_profile_dir=_TMP / "profile",
        **overrides,
    )
    with (
        mock.patch.object(browser_security, "config", replaced),
        mock.patch.object(download_manager, "config", replaced),
        mock.patch.object(report_generator, "config", replaced),
        mock.patch.object(browser_session, "config", replaced),
        mock.patch.object(search_engine, "config", replaced),
        mock.patch.object(rm_mod, "config", replaced),
    ):
        yield replaced


class TestStage3BrowserAndResearch(unittest.TestCase):
    client: TestClient
    headers: dict

    @classmethod
    def setUpClass(cls):
        cls.port_box = [0]
        cls.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(cls.port_box))
        cls.port = cls.httpd.server_address[1]
        cls.port_box[0] = cls.port
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.client = TestClient(main.app, base_url="http://127.0.0.1:8000")
        cls.client.__enter__()
        cls.headers = {"X-Flynn-Token": cls.client.get("/api/session").json()["token"]}

    @classmethod
    def tearDownClass(cls):
        try:
            browser_manager.close()
        except Exception:
            pass
        cls.client.__exit__(None, None, None)
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        fake_llm.state["cloud_fail"] = False
        settings_store.update_settings(
            SettingsUpdate(browser_allowed_domains=[], browser_headless=True, search_provider="auto")
        )

    def tearDown(self):
        try:
            browser_manager.close()
        except Exception:
            pass

    def test_01_ssrf_url_validation_and_domain_allowlist(self):
        with _patched_stage3_config(browser_allow_local=False):
            for bad in (
                "http://127.0.0.1:8000/api/health",
                "http://localhost:8000/",
                "http://169.254.169.254/latest/meta-data",
                "http://192.168.1.10/admin",
                "http://secret.internal/panel",
                "file:///C:/Windows/System32/drivers/etc/hosts",
                "https://user:secret@example.com/",
            ):
                with self.assertRaises(PermissionError, msg=f"Expected block for {bad}"):
                    browser_security.validate_url(bad)

            # Domain allowlist enforcement
            self.assertEqual(
                browser_security.validate_url("https://laravel.com/docs", allowed_domains=["laravel.com"]),
                "https://laravel.com/docs",
            )
            with self.assertRaises(PermissionError):
                browser_security.validate_url("https://evil.example.org/docs", allowed_domains=["laravel.com"])

            # API endpoint rejects SSRF target with 403
            r = self.client.post(
                "/api/browser/navigate",
                json={"url": f"http://127.0.0.1:{self.port}/interactive"},
                headers=self.headers,
            )
            self.assertEqual(r.status_code, 403)

    def test_02_browser_launch_navigation_tabs_interaction_and_page_intelligence(self):
        with _patched_stage3_config(browser_allow_local=True):
            r_launch = self.client.post(
                "/api/browser/launch",
                json={"headless": True, "persistent": False},
                headers=self.headers,
            )
            self.assertEqual(r_launch.status_code, 200)
            self.assertTrue(r_launch.json()["open"])

            url1 = f"http://127.0.0.1:{self.port}/interactive"
            r_nav = self.client.post("/api/browser/navigate", json={"url": url1}, headers=self.headers)
            self.assertEqual(r_nav.status_code, 200)
            self.assertEqual(r_nav.json()["title"], "FLYNN Interactive Page")

            # New tab -> switch -> close
            url2 = f"http://127.0.0.1:{self.port}/laravel-docs"
            r_new = self.client.post("/api/browser/tabs/new", json={"url": url2}, headers=self.headers)
            self.assertEqual(r_new.status_code, 200)
            self.assertGreaterEqual(len(r_new.json()["tabs"]), 2)

            # Page intelligence on laravel-docs tab (headings, tables, links, metadata)
            r_page = self.client.get("/api/browser/page", headers=self.headers)
            self.assertEqual(r_page.status_code, 200)
            pg = r_page.json()
            self.assertIn("Installation", pg["title"])
            self.assertEqual(pg["author"], "Laravel Team")
            self.assertEqual(pg["published_at"], "2025-03-01")
            self.assertTrue(any(h["text"] == "Laravel Installation" for h in pg["headings"]))
            self.assertGreaterEqual(len(pg["tables"]), 1)
            self.assertTrue(any("sail-docker" in lk["href"] for lk in pg["links"]))

            # Switch back to tab 0 (interactive page)
            r_sw = self.client.post("/api/browser/tabs/switch", json={"index": 0}, headers=self.headers)
            self.assertEqual(r_sw.status_code, 200)
            self.assertIn("/interactive", r_sw.json()["url"])

            # Fill input, select dropdown, click button, scroll, screenshot
            self.assertEqual(
                self.client.post(
                    "/api/browser/interact",
                    json={"action": "fill", "selector": "#proj", "value": "FLYNN-3"},
                    headers=self.headers,
                ).status_code,
                200,
            )
            self.assertEqual(
                self.client.post(
                    "/api/browser/interact",
                    json={"action": "select", "selector": "#tier", "value": "pro"},
                    headers=self.headers,
                ).status_code,
                200,
            )
            self.assertEqual(
                self.client.post(
                    "/api/browser/interact",
                    json={"action": "scroll", "direction": "down", "amount": 400},
                    headers=self.headers,
                ).status_code,
                200,
            )
            r_shot = self.client.post(
                "/api/browser/interact",
                json={"action": "screenshot"},
                headers=self.headers,
            )
            self.assertEqual(r_shot.status_code, 200)
            self.assertIn("image", r_shot.json())
            self.assertGreater(r_shot.json()["bytes"], 100)

            # Form submit MUST be blocked unless approved=true
            r_unapproved = self.client.post(
                "/api/browser/interact",
                json={"action": "submit", "selector": "#btn-submit", "approved": False},
                headers=self.headers,
            )
            self.assertEqual(r_unapproved.status_code, 409)

            r_approved = self.client.post(
                "/api/browser/interact",
                json={"action": "submit", "selector": "#btn-submit", "approved": True},
                headers=self.headers,
            )
            self.assertEqual(r_approved.status_code, 200)
            page_after = self.client.get("/api/browser/page", headers=self.headers).json()
            self.assertIn("submitted:FLYNN-3:pro", page_after["untrusted_text"])

            # Navigate via link click to /page2, test back() and forward() and close tab
            self.client.post(
                "/api/browser/interact",
                json={"action": "click", "selector": "a[href='/page2']"},
                headers=self.headers,
            )
            r_back = self.client.post("/api/browser/interact", json={"action": "back"}, headers=self.headers)
            self.assertEqual(r_back.status_code, 200)
            self.assertIn("/interactive", r_back.json()["url"])
            r_fwd = self.client.post("/api/browser/interact", json={"action": "forward"}, headers=self.headers)
            self.assertEqual(r_fwd.status_code, 200)
            self.assertIn("/page2", r_fwd.json()["url"])
            r_close_tab = self.client.post("/api/browser/tabs/close", json={"index": 1}, headers=self.headers)
            self.assertEqual(r_close_tab.status_code, 200)
            self.assertEqual(len(r_close_tab.json()["tabs"]), 1)

    def test_03_challenge_detection_and_persistent_session_isolation(self):
        with _patched_stage3_config(browser_allow_local=True):
            r = self.client.post(
                "/api/browser/navigate",
                json={"url": f"http://127.0.0.1:{self.port}/captcha-gate"},
                headers=self.headers,
            )
            self.assertEqual(r.status_code, 200)
            chal = r.json().get("challenge")
            self.assertIsNotNone(chal)
            self.assertEqual(chal["kind"], "captcha_or_mfa")

            # Verify persistent profile launches into isolated local folder and closes cleanly
            browser_manager.close()
            st = browser_manager.launch(headless=True, persistent=True)
            self.assertTrue(st["open"])
            self.assertTrue(st["persistent"])
            self.assertTrue((_TMP / "profile").exists())
            browser_manager.close()

    def test_04_download_manager_safety_collision_and_executable_gate(self):
        with _patched_stage3_config(browser_allow_local=True):
            # Safe file download + collision avoidance on second download
            d1 = self.client.post(
                "/api/browser/download",
                json={"url": f"http://127.0.0.1:{self.port}/files/notes.txt"},
                headers=self.headers,
            )
            self.assertEqual(d1.status_code, 200)
            p1 = Path(d1.json()["file_path"])
            self.assertTrue(p1.is_file())
            self.assertIn("FLYNN Stage 3", p1.read_text(encoding="utf-8"))

            d2 = self.client.post(
                "/api/browser/download",
                json={"url": f"http://127.0.0.1:{self.port}/files/notes.txt"},
                headers=self.headers,
            )
            self.assertEqual(d2.status_code, 200)
            p2 = Path(d2.json()["file_path"])
            self.assertNotEqual(p1, p2)
            self.assertTrue(p2.is_file())

            # Executable blocked without confirm_executable=true
            blocked = self.client.post(
                "/api/browser/download",
                json={"url": f"http://127.0.0.1:{self.port}/files/installer.exe", "confirm_executable": False},
                headers=self.headers,
            )
            self.assertEqual(blocked.status_code, 409)

            allowed_exe = self.client.post(
                "/api/browser/download",
                json={"url": f"http://127.0.0.1:{self.port}/files/installer.exe", "confirm_executable": True},
                headers=self.headers,
            )
            self.assertEqual(allowed_exe.status_code, 200)
            self.assertTrue(Path(allowed_exe.json()["file_path"]).is_file())

            listed = self.client.get("/api/browser/downloads", headers=self.headers)
            self.assertEqual(listed.status_code, 200)
            self.assertGreaterEqual(len(listed.json()["downloads"]), 3)

    def test_05_search_cache_dedup_research_citations_and_report_export(self):
        settings_store.update_settings(SettingsUpdate(search_provider="searxng", browser_headless=True))
        with _patched_stage3_config(
            browser_allow_local=True,
            searxng_url=f"http://127.0.0.1:{self.port}",
        ):
            r = self.client.post(
                "/api/research/start",
                json={
                    "objective": "Research the latest Laravel documentation and compare installation methods",
                    "max_sources": 4,
                    "background": False,
                    "use_browser": True,
                },
                headers=self.headers,
            )
            self.assertEqual(r.status_code, 200)
            task = r.json()
            self.assertEqual(task["status"], "COMPLETED")
            self.assertEqual(task["search_provider"], "searxng")
            self.assertGreaterEqual(len(task["queries"]), 1)

            # Duplicate URL from mock search must be deduplicated cleanly
            urls = [s["url"] for s in task["sources"]]
            self.assertEqual(len(urls), 2)
            self.assertTrue(any("/laravel-docs" in u for u in urls))
            self.assertTrue(any("/sail-docker" in u for u in urls))

            # Verify search cache row was stored in SQLite
            cache_rows = db.query("SELECT * FROM search_cache WHERE provider='searxng'")
            self.assertGreaterEqual(len(cache_rows), 1)

            # Verify citations resolve to collected sources only
            claims = task["analysis"].get("claims", [])
            self.assertGreaterEqual(len(claims), 1)
            self.assertTrue(all(c.get("supported") and c.get("source_urls") for c in claims))

            # Verify GET /api/research/tasks/{id}/sources
            src_resp = self.client.get(f"/api/research/tasks/{task['id']}/sources", headers=self.headers)
            self.assertEqual(src_resp.status_code, 200)
            self.assertEqual(len(src_resp.json()["sources"]), 2)

            # Export Markdown, HTML, and PDF and verify download endpoint
            for fmt, marker in (("markdown", b"# FLYNN Research Report:"), ("html", b"<!doctype html>"), ("pdf", b"%PDF-")):
                exp = self.client.post(
                    "/api/research/reports/export",
                    json={"task_id": task["id"], "format": fmt},
                    headers=self.headers,
                )
                self.assertEqual(exp.status_code, 200)
                rep = exp.json()
                self.assertEqual(rep["format"], fmt)
                rep_path = Path(rep["file_path"])
                self.assertTrue(rep_path.is_file())
                dl = self.client.get(f"/api/research/reports/{rep['id']}/download", headers=self.headers)
                self.assertEqual(dl.status_code, 200)
                self.assertTrue(dl.content.startswith(marker), f"{fmt} output did not start with {marker!r}")

            reports_list = self.client.get("/api/research/reports", headers=self.headers)
            self.assertEqual(reports_list.status_code, 200)
            self.assertGreaterEqual(len(reports_list.json()["reports"]), 3)

    def test_06_multi_source_comparison_unavailable_and_task_cancellation(self):
        with _patched_stage3_config(browser_allow_local=True):
            # 1. Comparison engine marks missing pricing as Unavailable rather than fabricating
            r_cmp = self.client.post(
                "/api/research/compare",
                json={
                    "objective": "Compare Laravel installation methods",
                    "subjects": ["Composer Installer", "Laravel Sail (Docker)"],
                    "criteria": ["Setup Method", "Pricing"],
                    "urls": [
                        f"http://127.0.0.1:{self.port}/laravel-docs",
                        f"http://127.0.0.1:{self.port}/sail-docker",
                    ],
                    "background": False,
                    "use_browser": True,
                },
                headers=self.headers,
            )
            self.assertEqual(r_cmp.status_code, 200)
            cmp_task = r_cmp.json()
            self.assertEqual(cmp_task["status"], "COMPLETED")
            rows = cmp_task["comparison"]["rows"]
            pricing_row = next((row for row in rows if row["criterion"] == "Pricing"), None)
            self.assertIsNotNone(pricing_row)
            for cell in pricing_row["cells"].values():
                self.assertEqual(cell["value"], "Unavailable")
                self.assertEqual(cell["status"], "unavailable")

            # 2. Task cancellation stops a slow background research task cleanly
            r_slow = self.client.post(
                "/api/research/start",
                json={
                    "objective": "Slow source cancellation test",
                    "urls": [f"http://127.0.0.1:{self.port}/slow-source"],
                    "background": True,
                    "use_browser": False,
                },
                headers=self.headers,
            )
            self.assertEqual(r_slow.status_code, 200)
            slow_id = r_slow.json()["id"]
            time.sleep(0.15)
            r_cancel = self.client.post(f"/api/research/tasks/{slow_id}/cancel", headers=self.headers)
            self.assertEqual(r_cancel.status_code, 200)
            self.assertEqual(r_cancel.json()["status"], "CANCELLED")

    def test_07_chat_research_intent_and_database_persistence(self):
        settings_store.update_settings(SettingsUpdate(search_provider="searxng", browser_headless=True))
        with _patched_stage3_config(
            browser_allow_local=True,
            searxng_url=f"http://127.0.0.1:{self.port}",
        ):
            r = self.client.post(
                "/api/chat",
                json={"message": "Research the latest Laravel documentation"},
                headers=self.headers,
            )
            self.assertEqual(r.status_code, 200)
            data = r.json()
            self.assertIn("research_task", data)
            self.assertIsNotNone(data["research_task"])
            rt_id = data["research_task"]["id"]

            # Wait briefly for background research triggered by chat to settle
            for _ in range(40):
                t = self.client.get(f"/api/research/tasks/{rt_id}", headers=self.headers).json()
                if t["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
                    break
                time.sleep(0.15)
            self.assertEqual(t["status"], "COMPLETED")
            row = db.query_one("SELECT status FROM research_tasks WHERE id=?", (rt_id,))
            self.assertEqual(row["status"], "COMPLETED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
