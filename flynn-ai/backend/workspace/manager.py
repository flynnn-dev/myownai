"""Project Registry, Toolchain Detection & Workspace Management."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from config import config
from database import db, utcnow
from workspace import directory_manager, file_reader, file_writer
from workspace.permission_manager import validate_project_root
from workspace.workspace_scanner import scan_workspace

_TOOLCHAIN_SPECS: list[tuple[str, str, list[str]]] = [
    ("python", "Python", ["--version"]),
    ("pip", "pip", ["--version"]),
    ("pytest", "pytest", ["--version"]),
    ("node", "Node.js", ["--version"]),
    ("npm", "npm", ["--version"]),
    ("pnpm", "pnpm", ["--version"]),
    ("git", "Git", ["--version"]),
    ("php", "PHP", ["-v"]),
    ("composer", "Composer", ["--version"]),
    ("dotnet", ".NET SDK", ["--version"]),
    ("go", "Go", ["version"]),
    ("java", "Java", ["-version"]),
    ("docker", "Docker", ["--version"]),
    ("code", "VS Code / Editor", ["--version"]),
    ("powershell", "PowerShell", ["-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"]),
    ("wt", "Windows Terminal", ["--version"]),
]


def _safe_slug(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", name.strip().lower()).strip("-._")
    return slug[:60] or "flynn-project"


def _starter_files(stack: str, project_name: str, description: str) -> dict[str, str]:
    desc = description or f"{project_name} built with FLYNN AI."
    if stack == "react-ts-tailwind":
        pkg = {
            "name": _safe_slug(project_name),
            "private": True,
            "version": "0.1.0",
            "type": "module",
            "scripts": {
                "dev": "vite",
                "build": "tsc -b && vite build",
                "typecheck": "tsc -b",
                "preview": "vite preview",
            },
            "dependencies": {
                "react": "^19.0.0",
                "react-dom": "^19.0.0",
            },
            "devDependencies": {
                "@tailwindcss/vite": "^4.0.0",
                "@types/react": "^19.0.0",
                "@types/react-dom": "^19.0.0",
                "@vitejs/plugin-react": "^4.3.4",
                "tailwindcss": "^4.0.0",
                "typescript": "^5.7.0",
                "vite": "^6.1.0",
            },
        }
        return {
            "package.json": json.dumps(pkg, indent=2) + "\n",
            "vite.config.ts": (
                "import { defineConfig } from 'vite'\n"
                "import react from '@vitejs/plugin-react'\n"
                "import tailwindcss from '@tailwindcss/vite'\n\n"
                "export default defineConfig({\n"
                "  plugins: [react(), tailwindcss()],\n"
                "})\n"
            ),
            "tsconfig.json": json.dumps({
                "compilerOptions": {
                    "target": "ES2022",
                    "useDefineForClassFields": True,
                    "lib": ["ES2022", "DOM", "DOM.Iterable"],
                    "module": "ESNext",
                    "skipLibCheck": True,
                    "moduleResolution": "bundler",
                    "allowImportingTsExtensions": True,
                    "isolatedModules": True,
                    "moduleDetection": "force",
                    "noEmit": True,
                    "jsx": "react-jsx",
                    "strict": True,
                },
                "include": ["src"],
            }, indent=2) + "\n",
            "index.html": (
                "<!doctype html>\n<html lang=\"en\">\n  <head>\n"
                "    <meta charset=\"UTF-8\" />\n"
                "    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" />\n"
                f"    <title>{project_name}</title>\n"
                "  </head>\n  <body class=\"bg-slate-950 text-slate-100\">\n"
                "    <div id=\"root\"></div>\n"
                "    <script type=\"module\" src=\"/src/main.tsx\"></script>\n"
                "  </body>\n</html>\n"
            ),
            "src/index.css": "@import \"tailwindcss\";\n",
            "src/main.tsx": (
                "import { StrictMode } from 'react'\n"
                "import { createRoot } from 'react-dom/client'\n"
                "import './index.css'\n"
                "import App from './App.tsx'\n\n"
                "createRoot(document.getElementById('root')!).render(\n"
                "  <StrictMode>\n    <App />\n  </StrictMode>,\n)\n"
            ),
            "src/App.tsx": (
                f"export default function App() {{\n"
                "  return (\n"
                "    <main className=\"min-h-screen flex items-center justify-center p-8\">\n"
                "      <div className=\"max-w-xl rounded-2xl border border-cyan-500/30 bg-slate-900/70 p-8 text-center\">\n"
                f"        <h1 className=\"text-3xl font-bold text-cyan-300\">{project_name}</h1>\n"
                f"        <p className=\"mt-3 text-slate-300\">{desc}</p>\n"
                "      </div>\n    </main>\n  )\n}\n"
            ),
            ".gitignore": "node_modules/\ndist/\n.env\n*.log\n",
            "README.md": (
                f"# {project_name}\n\n{desc}\n\n"
                "## Run Locally\n```powershell\nnpm install\nnpm run dev\n```\n\n"
                "## Build & Typecheck\n```powershell\nnpm run typecheck\nnpm run build\n```\n"
            ),
        }

    if stack == "python-fastapi":
        return {
            "requirements.txt": "fastapi>=0.115\nuvicorn>=0.32\npytest>=8.0\n",
            "main.py": (
                "from fastapi import FastAPI\n\n"
                f"app = FastAPI(title={json.dumps(project_name)})\n\n\n"
                "@app.get('/health')\n"
                "def health():\n"
                f"    return {{'status': 'ok', 'project': {json.dumps(project_name)}}}\n"
            ),
            "tests/test_app.py": (
                "import unittest\nfrom main import health\n\n\n"
                "class TestApp(unittest.TestCase):\n"
                "    def test_health(self):\n"
                "        self.assertEqual(health()['status'], 'ok')\n\n\n"
                "if __name__ == '__main__':\n"
                "    unittest.main()\n"
            ),
            ".gitignore": ".venv/\n__pycache__/\n.env\n*.pyc\n",
            "README.md": (
                f"# {project_name}\n\n{desc}\n\n"
                "## Run Locally\n```powershell\npython -m venv .venv\n"
                ".\\.venv\\Scripts\\pip install -r requirements.txt\n"
                ".\\.venv\\Scripts\\uvicorn main:app --reload\n```\n"
                "## Test\n```powershell\npython -m unittest discover -s tests -v\n```\n"
            ),
        }

    if stack == "node-express":
        pkg = {
            "name": _safe_slug(project_name),
            "version": "0.1.0",
            "type": "module",
            "scripts": {"start": "node src/server.js", "test": "node --test"},
            "dependencies": {"express": "^4.21.0"},
        }
        return {
            "package.json": json.dumps(pkg, indent=2) + "\n",
            "src/server.js": (
                "import express from 'express';\n"
                "const app = express();\n"
                "app.use(express.json());\n"
                f"app.get('/health', (_req, res) => res.json({{ status: 'ok', project: {json.dumps(project_name)} }}));\n"
                "const port = process.env.PORT || 3000;\n"
                "app.listen(port, '127.0.0.1', () => console.log(`Listening on http://127.0.0.1:${port}`));\n"
            ),
            ".gitignore": "node_modules/\n.env\n*.log\n",
            "README.md": f"# {project_name}\n\n{desc}\n\n```powershell\nnpm install\nnpm start\n```\n",
        }

    if stack == "php-laravel":
        return {
            "composer.json": json.dumps({
                "name": f"flynn/{_safe_slug(project_name)}",
                "description": desc,
                "require": {"php": "^8.2", "laravel/framework": "^11.0"},
            }, indent=2) + "\n",
            "routes/api.php": (
                "<?php\n\nuse Illuminate\\Support\\Facades\\Route;\n\n"
                f"Route::get('/health', fn () => ['status' => 'ok', 'project' => {json.dumps(project_name)}]);\n"
            ),
            ".env.example": f"APP_NAME={project_name}\nAPP_ENV=local\nDB_CONNECTION=sqlite\n",
            ".gitignore": "vendor/\n.env\nnode_modules/\n",
            "README.md": (
                f"# {project_name}\n\n{desc}\n\n"
                "To scaffold a full Laravel runtime:\n"
                "```powershell\ncomposer create-project laravel/laravel .\n```\n"
            ),
        }

    return {
        "README.md": f"# {project_name}\n\n{desc}\n",
        ".gitignore": ".env\n*.log\n",
    }


class WorkspaceManager:
    def __init__(self) -> None:
        self._tc_lock = threading.Lock()
        self._toolchain_cache: dict[str, Any] | None = None

    def detect_toolchain(self, force: bool = False) -> dict[str, Any]:
        """Probe actually installed development tools on Windows without assuming availability."""
        with self._tc_lock:
            if self._toolchain_cache is not None and not force:
                return self._toolchain_cache

        tools: dict[str, dict[str, Any]] = {}
        for tool_id, label, ver_args in _TOOLCHAIN_SPECS:
            path = shutil.which(tool_id)
            if tool_id == "python" and not path:
                path = sys.executable
            if not path:
                tools[tool_id] = {"id": tool_id, "label": label, "installed": False, "path": None, "version": None}
                continue
            version = None
            try:
                proc = subprocess.run(
                    [path, *ver_args],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                    shell=False,
                )
                out = (proc.stdout or proc.stderr or "").strip().splitlines()
                version = out[0][:120] if out else None
            except Exception:
                version = None
            tools[tool_id] = {
                "id": tool_id,
                "label": label,
                "installed": True,
                "path": path,
                "version": version,
            }

        result = {
            "tools": tools,
            "installed_count": sum(1 for t in tools.values() if t["installed"]),
            "total_count": len(tools),
            "projects_root": str(config.projects_root),
        }
        with self._tc_lock:
            self._toolchain_cache = result
        return result

    def _hydrate(self, row: dict[str, Any] | None) -> dict[str, Any] | None:
        if not row:
            return None
        out = dict(row)
        p = Path(out["path"])
        out["exists"] = p.is_dir()
        return out

    def list_projects(self) -> list[dict[str, Any]]:
        rows = db.query("SELECT * FROM projects ORDER BY last_activity DESC, id DESC")
        return [self._hydrate(r) for r in rows if r]  # type: ignore[misc]

    def get_project(self, project_id: int) -> dict[str, Any]:
        row = db.query_one("SELECT * FROM projects WHERE id=?", (project_id,))
        if not row:
            raise KeyError(f"Project #{project_id} not found.")
        return self._hydrate(row)  # type: ignore[return-value]

    def project_root(self, project_id: int) -> Path:
        proj = self.get_project(project_id)
        return validate_project_root(proj["path"], must_exist=True)

    def touch_project(self, project_id: int) -> None:
        now = utcnow()
        db.execute("UPDATE projects SET last_activity=?, updated_at=? WHERE id=?", (now, now, project_id))

    def register_project(self, path: str | Path, *, name: str | None = None, description: str = "") -> dict[str, Any]:
        root = validate_project_root(path, must_exist=True)
        existing = db.query_one("SELECT * FROM projects WHERE path=?", (str(root),))
        now = utcnow()
        if existing:
            db.execute(
                "UPDATE projects SET name=?, description=?, last_activity=?, updated_at=? WHERE id=?",
                (name or existing["name"], description or existing["description"], now, now, existing["id"]),
            )
            self.refresh_index(int(existing["id"]))
            return self.get_project(int(existing["id"]))

        scan = scan_workspace(root)
        proj_name = (name or root.name).strip()[:100]
        cur = db.execute(
            "INSERT INTO projects(name, path, language, framework, description, status, last_activity, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?)",
            (proj_name, str(root), scan["primary_language"], scan["primary_framework"], description[:1000], now, now, now),
        )
        project_id = int(cur.lastrowid)
        self._save_scan(project_id, scan)
        db.audit("dev_project_registered", project_id=project_id, path=str(root), name=proj_name)
        return self.get_project(project_id)

    def create_project(
        self,
        name: str,
        *,
        stack: str = "react-ts-tailwind",
        parent_dir: str | Path | None = None,
        description: str = "",
        files: dict[str, str] | None = None,
        initialize_git: bool = False,
    ) -> dict[str, Any]:
        clean_name = name.strip()[:100]
        if not clean_name:
            raise ValueError("Project name is required.")
        slug = _safe_slug(clean_name)
        base_dir = Path(parent_dir) if parent_dir else config.projects_root
        base_dir.mkdir(parents=True, exist_ok=True)
        target_root = validate_project_root(base_dir / slug, must_exist=False)
        if target_root.exists() and any(target_root.iterdir()):
            raise FileExistsError(f"Directory '{target_root}' already exists and is not empty.")
        target_root.mkdir(parents=True, exist_ok=True)

        now = utcnow()
        cur = db.execute(
            "INSERT INTO projects(name, path, language, framework, description, status, last_activity, created_at, updated_at) "
            "VALUES (?, ?, 'unknown', 'unknown', ?, 'active', ?, ?, ?)",
            (clean_name, str(target_root), description[:1000], now, now, now),
        )
        project_id = int(cur.lastrowid)

        seed_files = files if files is not None else _starter_files(stack, clean_name, description)
        for rel_path, content in seed_files.items():
            file_writer.create_file(
                project_id,
                target_root,
                rel_path,
                content,
                overwrite=True,
                approved=True,
                validate=True,
            )

        if initialize_git and shutil.which("git"):
            try:
                subprocess.run(["git", "init"], cwd=str(target_root), capture_output=True, timeout=10, shell=False)
            except Exception:
                pass

        self.refresh_index(project_id)
        db.audit("dev_project_created", project_id=project_id, path=str(target_root), stack=stack)
        return self.get_project(project_id)

    def unregister_project(self, project_id: int) -> bool:
        """Remove a project from FLYNN's registry only (NEVER deletes files on disk)."""
        proj = self.get_project(project_id)
        db.execute("DELETE FROM projects WHERE id=?", (project_id,))
        db.audit("dev_project_unregistered", project_id=project_id, path=proj["path"])
        return True

    def _save_scan(self, project_id: int, scan: dict[str, Any]) -> None:
        now = utcnow()
        db.execute(
            "UPDATE projects SET language=?, framework=?, last_activity=?, updated_at=? WHERE id=?",
            (scan["primary_language"], scan["primary_framework"], now, now, project_id),
        )
        with db.transaction():
            db.execute("DELETE FROM project_files_index WHERE project_id=?", (project_id,))
            for f in scan["files_index"]:
                db.execute(
                    "INSERT OR REPLACE INTO project_files_index"
                    "(project_id, rel_path, language, size_bytes, sha256, is_entry_point, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        project_id,
                        f["rel_path"],
                        f["language"],
                        f["size_bytes"],
                        f["sha256"],
                        1 if f["is_entry_point"] else 0,
                        now,
                    ),
                )

    def refresh_index(self, project_id: int) -> dict[str, Any]:
        root = self.project_root(project_id)
        scan = scan_workspace(root)
        self._save_scan(project_id, scan)
        return scan

    # Convenience wrappers
    def tree(self, project_id: int, max_depth: int = 5) -> list[dict[str, Any]]:
        return directory_manager.list_tree(self.project_root(project_id), max_depth=max_depth)

    def read_file(self, project_id: int, rel_path: str, start_line: int | None = None, end_line: int | None = None):
        return file_reader.read_file(self.project_root(project_id), rel_path, start_line=start_line, end_line=end_line)

    def search_code(self, project_id: int, query: str, is_regex: bool = False):
        return file_reader.search_code(self.project_root(project_id), query, is_regex=is_regex)

    def create_file(self, project_id: int, rel_path: str, content: str, *, overwrite: bool = False, task_id: int | None = None):
        return file_writer.create_file(
            project_id, self.project_root(project_id), rel_path, content, overwrite=overwrite, task_id=task_id
        )

    def update_file(
        self,
        project_id: int,
        rel_path: str,
        new_content: str | None = None,
        *,
        target: str | None = None,
        replacement: str | None = None,
        task_id: int | None = None,
    ):
        return file_writer.update_file(
            project_id,
            self.project_root(project_id),
            rel_path,
            new_content,
            target=target,
            replacement=replacement,
            task_id=task_id,
        )

    def create_folder(self, project_id: int, rel_path: str):
        return directory_manager.create_directory(self.project_root(project_id), rel_path)

    def rename_path(self, project_id: int, old_rel: str, new_rel: str, *, task_id: int | None = None):
        return directory_manager.rename_path(project_id, self.project_root(project_id), old_rel, new_rel, task_id=task_id)


workspace_manager = WorkspaceManager()
