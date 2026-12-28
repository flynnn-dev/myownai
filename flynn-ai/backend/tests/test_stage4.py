"""FLYNN Stage 4 automated test suite.

Covers toolchain detection, workspace registration/creation, OS/path/symlink security,
secret file exclusion & redaction, file read/create/targeted update/syntax validation/diff,
controlled command validation/allowlist/blocklist, restricted env, real subprocess timeout
& cancellation, real unittest execution, intelligent debugging & retry cap, real Git
status/checkpoint/branch/diff/commit/push approvals, project-isolated SQLite memory,
code review severities, API auth, and the full React+TS+Tailwind portfolio workflow.
"""
from __future__ import annotations

import contextlib
import dataclasses
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

FAKE_PORT = 11555
_TMP = Path(tempfile.mkdtemp(prefix="flynn-s4-"))
_PROJECTS_TMP = _TMP / "projects"
_PROJECTS_TMP.mkdir(parents=True, exist_ok=True)

os.environ.setdefault("FLYNN_DB_PATH", str(_TMP / "stage4.db"))
os.environ.setdefault("FLYNN_LOG_DIR", str(_TMP / "logs"))
os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("OPENAI_BASE_URL", f"http://127.0.0.1:{FAKE_PORT}/v1")
os.environ.setdefault("OPENAI_MODEL", "gpt-test")
os.environ.setdefault("OLLAMA_HOST", f"http://127.0.0.1:{FAKE_PORT}")
os.environ.setdefault("OLLAMA_MODEL", "llama-test")
os.environ.setdefault("FLYNN_PROVIDER_MODE", "hybrid")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fake_llm  # noqa: E402
import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import config as cfg_mod  # noqa: E402
import main  # noqa: E402
import importlib  # noqa: E402
from developer import project_memory  # noqa: E402
from git import repository_manager as git_repo_mod  # noqa: E402
cmd_mod = importlib.import_module("terminal.command_manager")  # noqa: E402
from terminal.process_manager import restricted_env  # noqa: E402
from workspace import manager as ws_mod, permission_manager  # noqa: E402
from workspace.permission_manager import is_secret_path, redact_secrets, resolve_workspace_path  # noqa: E402

try:
    httpx.get(f"http://127.0.0.1:{FAKE_PORT}/api/tags", timeout=0.5, trust_env=False)
except Exception:
    fake_llm.start(FAKE_PORT)


@contextlib.contextmanager
def _patched_dev_config(**overrides):
    replaced = dataclasses.replace(cfg_mod.config, projects_root=_PROJECTS_TMP, **overrides)
    with (
        mock.patch.object(ws_mod, "config", replaced),
        mock.patch.object(permission_manager, "config", replaced),
        mock.patch.object(git_repo_mod, "config", replaced),
        mock.patch.object(cmd_mod, "config", replaced),
    ):
        yield replaced


class TestStage4DeveloperSuite(unittest.TestCase):
    client: TestClient
    headers: dict

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app, base_url="http://127.0.0.1:8000")
        cls.client.__enter__()
        cls.headers = {"X-Flynn-Token": cls.client.get("/api/session").json()["token"]}

    @classmethod
    def tearDownClass(cls):
        cmd_mod.command_manager.cancel_all("teardown")
        cls.client.__exit__(None, None, None)

    def setUp(self):
        fake_llm.state["cloud_fail"] = False

    def test_01_api_security_and_toolchain_detection(self):
        # Unauthenticated request must return 401
        r_unauth = self.client.get("/api/developer/projects")
        self.assertEqual(r_unauth.status_code, 401)

        r_tc = self.client.get("/api/developer/toolchain?force=true", headers=self.headers)
        self.assertEqual(r_tc.status_code, 200)
        tools = r_tc.json()["tools"]
        self.assertTrue(tools["python"]["installed"])
        self.assertTrue(tools["git"]["installed"])
        self.assertIn("docker", tools)  # reported honestly as installed=True/False
        self.assertEqual(isinstance(tools["docker"]["installed"], bool), True)

    def test_02_workspace_permissions_traversal_symlink_and_secrets(self):
        with _patched_dev_config():
            # Reject system directory and drive root
            r_sys = self.client.post(
                "/api/developer/projects/register",
                json={"path": r"C:\Windows"},
                headers=self.headers,
            )
            self.assertEqual(r_sys.status_code, 403)
            r_drv = self.client.post(
                "/api/developer/projects/register",
                json={"path": "C:\\"},
                headers=self.headers,
            )
            self.assertEqual(r_drv.status_code, 403)

            # Create temp workspace
            pdir = _TMP / "sec_proj"
            pdir.mkdir(exist_ok=True)
            (pdir / "hello.py").write_text("VALUE = 1\n", encoding="utf-8")
            (pdir / ".env").write_text("OPENAI_API_KEY=sk-1234567890abcdefghij12345\n", encoding="utf-8")
            (pdir / ".env.example").write_text("OPENAI_API_KEY=\n", encoding="utf-8")
            (pdir / "id_rsa").write_text("PRIVATE KEY DATA", encoding="utf-8")

            reg = self.client.post(
                "/api/developer/projects/register",
                json={"path": str(pdir), "name": "SecProj"},
                headers=self.headers,
            )
            self.assertEqual(reg.status_code, 200)
            pid = reg.json()["id"]

            # Path traversal & absolute path blocked
            for bad in ("../outside.txt", "a/../../etc/passwd", r"C:\Windows\win.ini", "/etc/passwd"):
                r = self.client.get(
                    f"/api/developer/projects/{pid}/file",
                    params={"path": bad},
                    headers=self.headers,
                )
                self.assertEqual(r.status_code, 403, f"Expected 403 for {bad}")

            # Symlink escape blocked (mocked is_symlink so test needs no Windows admin/Dev Mode)
            with mock.patch.object(Path, "is_symlink", return_value=True):
                with self.assertRaises(PermissionError):
                    resolve_workspace_path(pdir, "hello.py")

            # Secret files blocked from read and search; .env.example permitted
            self.assertTrue(is_secret_path(".env"))
            self.assertTrue(is_secret_path("config/server.key"))
            self.assertFalse(is_secret_path(".env.example"))
            for secret_rel in (".env", "id_rsa"):
                rs = self.client.get(
                    f"/api/developer/projects/{pid}/file",
                    params={"path": secret_rel},
                    headers=self.headers,
                )
                self.assertEqual(rs.status_code, 403)
            r_ex = self.client.get(
                f"/api/developer/projects/{pid}/file",
                params={"path": ".env.example"},
                headers=self.headers,
            )
            self.assertEqual(r_ex.status_code, 200)
            # Search must NOT leak .env contents
            r_search = self.client.get(
                f"/api/developer/projects/{pid}/files",
                params={"q": "sk-1234567890"},
                headers=self.headers,
            )
            self.assertEqual(r_search.status_code, 200)
            self.assertEqual(r_search.json()["matches"], [])

            # Redaction helper
            red = redact_secrets("OPENAI_API_KEY=sk-1234567890abcdefghij12345\nDB_PASSWORD=supersecret")
            self.assertNotIn("sk-1234567890", red)
            self.assertNotIn("supersecret", red)

    def test_03_file_crud_syntax_validation_and_diff_tracking(self):
        with _patched_dev_config():
            proj = self.client.post(
                "/api/developer/projects/create",
                json={"name": "FileOps Demo", "stack": "python-fastapi", "initialize_git": False},
                headers=self.headers,
            ).json()
            pid = proj["id"]

            # Folder creation
            rf = self.client.post(
                f"/api/developer/projects/{pid}/folder/create",
                json={"path": "src/utils"},
                headers=self.headers,
            )
            self.assertEqual(rf.status_code, 200)

            # Invalid Python syntax rejected
            r_bad = self.client.post(
                f"/api/developer/projects/{pid}/file/create",
                json={"path": "src/utils/bad.py", "content": "def broken(:\n  pass\n"},
                headers=self.headers,
            )
            self.assertEqual(r_bad.status_code, 422)

            # Valid create
            r_ok = self.client.post(
                f"/api/developer/projects/{pid}/file/create",
                json={"path": "src/utils/math_ops.py", "content": "def mul(a: int, b: int) -> int:\n    return a * b\n"},
                headers=self.headers,
            )
            self.assertEqual(r_ok.status_code, 200)

            # Targeted update returns unified diff
            r_upd = self.client.put(
                f"/api/developer/projects/{pid}/file/update",
                json={"path": "src/utils/math_ops.py", "target": "return a * b", "replacement": "return int(a) * int(b)"},
                headers=self.headers,
            )
            self.assertEqual(r_upd.status_code, 200)
            self.assertIn("-    return a * b", r_upd.json()["diff"])
            self.assertIn("+    return int(a) * int(b)", r_upd.json()["diff"])

            # Rename
            r_ren = self.client.post(
                f"/api/developer/projects/{pid}/file/rename",
                json={"old_path": "src/utils/math_ops.py", "new_path": "src/utils/calc.py"},
                headers=self.headers,
            )
            self.assertEqual(r_ren.status_code, 200)

            # README generator
            r_doc = self.client.post(
                f"/api/developer/projects/{pid}/docs/readme",
                params={"write": "true"},
                headers=self.headers,
            )
            self.assertEqual(r_doc.status_code, 200)
            self.assertTrue(r_doc.json()["written"])

    def test_04_command_validation_restricted_env_timeout_and_cancel(self):
        with _patched_dev_config():
            proj = self.client.post(
                "/api/developer/projects/create",
                json={"name": "CmdTest", "stack": "blank", "initialize_git": False},
                headers=self.headers,
            ).json()
            pid = proj["id"]

            # Restricted child env excludes FLYNN/OpenAI secrets
            env = restricted_env()
            self.assertNotIn("OPENAI_API_KEY", env)
            self.assertNotIn("FLYNN_API_TOKEN", env)

            # Blocked commands / shell injection
            for bad_cmd in (
                "cmd /c dir",
                "powershell -Command ls",
                "rm -rf /",
                "del secret.txt",
                "python -c print(1)",
                "node -e console.log(1)",
                "git status && python --version",
                "git status | findstr a",
            ):
                r = self.client.post(
                    "/api/developer/commands/execute",
                    json={"project_id": pid, "command": bad_cmd},
                    headers=self.headers,
                )
                self.assertEqual(r.status_code, 403, f"Expected 403 for {bad_cmd!r}")

            # Moderate-risk command blocked without approval (409)
            r_need = self.client.post(
                "/api/developer/commands/execute",
                json={"project_id": pid, "command": "pip install requests", "approved": False},
                headers=self.headers,
            )
            self.assertEqual(r_need.status_code, 409)

            # Safe command executes and captures stdout
            r_py = self.client.post(
                "/api/developer/commands/execute",
                json={"project_id": pid, "command": "python --version"},
                headers=self.headers,
            )
            self.assertEqual(r_py.status_code, 200)
            self.assertEqual(r_py.json()["status"], "completed")
            self.assertIn("Python", r_py.json()["stdout"] + r_py.json()["stderr"])

            # Timeout enforcement on slow script
            self.client.post(
                f"/api/developer/projects/{pid}/file/create",
                json={"path": "slow.py", "content": "import time\nprint('start', flush=True)\ntime.sleep(10)\n"},
                headers=self.headers,
            )
            r_to = self.client.post(
                "/api/developer/commands/execute",
                json={"project_id": pid, "command": ["python", "slow.py"], "approved": True, "timeout_s": 1.0},
                headers=self.headers,
            )
            self.assertEqual(r_to.status_code, 200)
            self.assertEqual(r_to.json()["status"], "timeout")

            # Active cancellation
            r_bg = self.client.post(
                "/api/developer/commands/execute",
                json={"project_id": pid, "command": ["python", "slow.py"], "approved": True, "background": True},
                headers=self.headers,
            )
            cid = r_bg.json()["command_id"]
            time.sleep(0.25)
            r_can = self.client.post(f"/api/developer/commands/{cid}/cancel", headers=self.headers)
            self.assertEqual(r_can.status_code, 200)
            time.sleep(0.3)
            hist = self.client.get(
                "/api/developer/commands/history",
                params={"project_id": pid},
                headers=self.headers,
            ).json()["commands"]
            target_rec = next(c for c in hist if c["command_id"] == cid)
            self.assertEqual(target_rec["status"], "cancelled")

    def test_05_testing_engine_debugging_workflow_and_retry_cap(self):
        with _patched_dev_config():
            proj = self.client.post(
                "/api/developer/projects/create",
                json={"name": "DebugApp", "stack": "blank", "initialize_git": True},
                headers=self.headers,
            ).json()
            pid = proj["id"]

            self.client.post(
                f"/api/developer/projects/{pid}/file/create",
                json={"path": "calc.py", "content": "def divide(a, b):\n    return a / b\n"},
                headers=self.headers,
            )
            self.client.post(
                f"/api/developer/projects/{pid}/file/create",
                json={
                    "path": "tests/test_calc.py",
                    "content": (
                        "import unittest\nfrom calc import divide\n\n"
                        "class TestCalc(unittest.TestCase):\n"
                        "    def test_zero(self):\n"
                        "        self.assertEqual(divide(10, 0), 0)\n"
                    ),
                },
                headers=self.headers,
            )

            # 1. Run tests -> MUST fail honestly
            tr_fail = self.client.post(
                "/api/developer/tests/run",
                json={"project_id": pid, "scope": "unit"},
                headers=self.headers,
            ).json()
            self.assertEqual(tr_fail["overall_status"], "failed")
            self.assertGreaterEqual(tr_fail["failed_count"], 1)

            # 2. Diagnose error -> proposes patch, waits for approval
            err_out = tr_fail["results"][0]["output"]
            dbg = self.client.post(
                "/api/developer/debug/analyze",
                json={"project_id": pid, "error_text": err_out},
                headers=self.headers,
            ).json()
            self.assertEqual(dbg["exception_type"], "ZeroDivisionError")
            self.assertEqual(dbg["status"], "waiting_approval")
            dbg_id = dbg["id"]

            # Must refuse unapproved apply
            r_un = self.client.post(
                f"/api/developer/debug/{dbg_id}/apply",
                json={"approved": False},
                headers=self.headers,
            )
            self.assertEqual(r_un.status_code, 403)

            # Approved apply patches file, runs tests, marks fixed
            r_app = self.client.post(
                f"/api/developer/debug/{dbg_id}/apply",
                json={"approved": True, "run_verification": True},
                headers=self.headers,
            )
            self.assertEqual(r_app.status_code, 200)
            self.assertEqual(r_app.json()["status"], "fixed")
            self.assertEqual(r_app.json()["verification"]["overall_status"], "passed")

            # Enforce retry cap (max 2 attempts)
            self.client.post(
                f"/api/developer/debug/{dbg_id}/apply",
                json={"approved": True, "patch_override": {"rel_path": "calc.py", "target": "return 0 if b == 0 else a / b", "replacement": "return 0 if b == 0 else a / b"}, "run_verification": False},
                headers=self.headers,
            )
            r_cap = self.client.post(
                f"/api/developer/debug/{dbg_id}/apply",
                json={"approved": True, "patch_override": {"rel_path": "calc.py", "target": "return 0 if b == 0 else a / b", "replacement": "return 0 if b == 0 else a / b"}, "run_verification": False},
                headers=self.headers,
            )
            self.assertEqual(r_cap.status_code, 409)

    def test_06_git_integration_checkpoints_and_approval_gates(self):
        with _patched_dev_config():
            proj = self.client.post(
                "/api/developer/projects/create",
                json={"name": "GitDemo", "stack": "blank", "initialize_git": True},
                headers=self.headers,
            ).json()
            pid = proj["id"]
            pdir = Path(proj["path"])

            # Local git identity strictly inside temp repo
            subprocess.run(["git", "config", "user.name", "Flynn Test"], cwd=str(pdir), check=True, shell=False)
            subprocess.run(["git", "config", "user.email", "test@flynn.local"], cwd=str(pdir), check=True, shell=False)

            st = self.client.get("/api/developer/git/status", params={"project_id": pid}, headers=self.headers).json()
            self.assertTrue(st["is_repo"])
            self.assertTrue(st["dirty"])

            # Commit blocked without explicit approval
            r_blk = self.client.post(
                "/api/developer/git/commit",
                json={"project_id": pid, "message": "initial", "approved": False},
                headers=self.headers,
            )
            self.assertEqual(r_blk.status_code, 403)

            # Approved initial commit succeeds
            r_c1 = self.client.post(
                "/api/developer/git/commit",
                json={"project_id": pid, "message": "initial", "approved": True},
                headers=self.headers,
            )
            self.assertEqual(r_c1.status_code, 200)
            self.assertTrue(r_c1.json()["committed"])

            # Modify README (simulate uncommitted user work) -> checkpoint MUST preserve it!
            (pdir / "README.md").write_text("# GitDemo\nUser WIP change.\n", encoding="utf-8")
            r_cp = self.client.post(
                "/api/developer/git/checkpoint",
                json={"project_id": pid, "label": "before-edit"},
                headers=self.headers,
            )
            self.assertEqual(r_cp.status_code, 200)
            self.assertTrue(r_cp.json()["created"])
            self.assertIn("User WIP change.", (pdir / "README.md").read_text(encoding="utf-8"))

            # Diff shows user edit
            r_diff = self.client.get("/api/developer/git/diff", params={"project_id": pid}, headers=self.headers).json()
            self.assertIn("+User WIP change.", r_diff["diff"])

            # Branch creation
            r_br = self.client.post(
                "/api/developer/git/branch",
                json={"project_id": pid, "name": "feat/stage4-test"},
                headers=self.headers,
            )
            self.assertEqual(r_br.status_code, 200)
            self.assertEqual(r_br.json()["branch"], "feat/stage4-test")

            # Push blocked without approval
            r_push = self.client.post(
                "/api/developer/git/push",
                json={"project_id": pid, "approved": False},
                headers=self.headers,
            )
            self.assertEqual(r_push.status_code, 403)

    def test_07_project_memory_isolation_and_code_review(self):
        with _patched_dev_config():
            p1 = self.client.post(
                "/api/developer/projects/create",
                json={"name": "ProjA", "stack": "blank", "initialize_git": False},
                headers=self.headers,
            ).json()["id"]
            p2 = self.client.post(
                "/api/developer/projects/create",
                json={"name": "ProjB", "stack": "blank", "initialize_git": False},
                headers=self.headers,
            ).json()["id"]

            project_memory.set_preferences(p1, {"style": "strict-ts"})
            self.assertEqual(project_memory.get_preferences(p1)["style"], "strict-ts")
            self.assertNotIn("style", project_memory.get_preferences(p2))

            # Refuse storing sensitive keys in project memory
            with self.assertRaises(ValueError):
                project_memory.set_preferences(p1, {"api_key": "secret"})

            # Plant review issues in ProjA and verify categorized findings
            self.client.post(
                f"/api/developer/projects/{p1}/file/create",
                json={
                    "path": "vuln.py",
                    "content": (
                        "import subprocess\n"
                        "API_KEY = 'sk-1234567890abcdefghijklmnop'\n"
                        "def run(x):\n"
                        "    return eval(x)\n"
                        "def sh(c):\n"
                        "    subprocess.run(c, shell=True)\n"
                        "# TODO: harden this\n"
                    ),
                },
                headers=self.headers,
            )
            rev = self.client.post(
                "/api/developer/review",
                json={"project_id": p1, "use_ai": False},
                headers=self.headers,
            )
            self.assertEqual(rev.status_code, 200)
            data = rev.json()
            self.assertGreaterEqual(data["counts"]["CRITICAL"], 1)
            self.assertGreaterEqual(data["counts"]["HIGH"], 2)
            self.assertGreaterEqual(data["counts"]["INFORMATIONAL"], 1)

    def test_08_definition_of_done_react_ts_tailwind_portfolio_workflow(self):
        with _patched_dev_config():
            prompt = (
                "Create a React and TypeScript portfolio project with Tailwind CSS. "
                "Build a professional homepage, projects section, skills section and contact section. "
                "Run the project and fix any build errors."
            )
            r_chat = self.client.post(
                "/api/chat",
                json={"message": prompt},
                headers=self.headers,
            )
            self.assertEqual(r_chat.status_code, 200)
            dev_task = r_chat.json().get("development_task")
            self.assertIsNotNone(dev_task)
            self.assertEqual(dev_task["status"], "WAITING_APPROVAL")
            self.assertGreaterEqual(len(dev_task["proposed_changes"]), 10)

            # Approve & execute (approve_commands=False keeps unit suite fast & offline without hitting npm registry)
            r_exec = self.client.post(
                f"/api/developer/tasks/{dev_task['id']}/approve",
                json={"approve_commands": False, "background": False},
                headers=self.headers,
            )
            self.assertEqual(r_exec.status_code, 200)
            done = r_exec.json()
            self.assertEqual(done["status"], "COMPLETED")
            report = done["report"]
            proj_dir = Path(report["project_path"])
            self.assertTrue(proj_dir.is_dir())

            for req_file in (
                "package.json",
                "vite.config.ts",
                "tsconfig.json",
                "index.html",
                "src/index.css",
                "src/App.tsx",
                "src/components/Navbar.tsx",
                "src/components/Hero.tsx",
                "src/components/Projects.tsx",
                "src/components/Skills.tsx",
                "src/components/Contact.tsx",
                "README.md",
            ):
                self.assertTrue((proj_dir / req_file).is_file(), f"Missing generated file: {req_file}")

            self.assertTrue(any("npm run dev" in cmd for cmd in report["run_instructions"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
