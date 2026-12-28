"""Workspace scanner: detects languages, frameworks, dependencies, entry points & file index."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

from workspace.permission_manager import is_secret_path

IGNORED_DIRS = frozenset({
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "vendor",
    "dist",
    "build",
    ".next",
    ".nuxt",
    ".output",
    "target",
    "bin",
    "obj",
    ".pytest_cache",
    ".mypy_cache",
    ".idea",
    ".vscode",
    "coverage",
})

EXT_TO_LANG: dict[str, str] = {
    ".py": "Python",
    ".pyw": "Python",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".mts": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".php": "PHP",
    ".blade.php": "Blade",
    ".java": "Java",
    ".cs": "C#",
    ".go": "Go",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "CSS",
    ".vue": "Vue",
    ".sql": "SQL",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".xml": "XML",
    ".md": "Markdown",
    ".txt": "Text",
    ".ps1": "PowerShell",
    ".sh": "Shell",
}

ENTRY_POINT_NAMES = frozenset({
    "main.py",
    "app.py",
    "manage.py",
    "artisan",
    "server.js",
    "server.ts",
    "index.js",
    "index.ts",
    "src/main.tsx",
    "src/main.ts",
    "src/App.tsx",
    "src/index.tsx",
    "src/index.ts",
    "app/page.tsx",
    "Program.cs",
    "main.go",
    "public/index.php",
})

CONFIG_FILE_NAMES = frozenset({
    "package.json",
    "tsconfig.json",
    "vite.config.ts",
    "vite.config.js",
    "next.config.js",
    "next.config.mjs",
    "next.config.ts",
    "tailwind.config.js",
    "tailwind.config.ts",
    "postcss.config.js",
    "composer.json",
    "requirements.txt",
    "pyproject.toml",
    "pytest.ini",
    "go.mod",
    "pom.xml",
    "Dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    ".env.example",
    "README.md",
    "artisan",
    "phpunit.xml",
})


def detect_language(rel_path: str) -> str:
    low = rel_path.lower()
    if low.endswith(".blade.php"):
        return "Blade"
    name = Path(low).name
    if name == "artisan":
        return "PHP"
    if name == "dockerfile":
        return "Docker"
    return EXT_TO_LANG.get(Path(low).suffix, "Text")


def _file_sha256_short(path: Path, max_bytes: int = 512_000) -> str:
    try:
        if path.stat().st_size > max_bytes:
            return ""
        h = hashlib.sha256()
        h.update(path.read_bytes())
        return h.hexdigest()[:32]
    except OSError:
        return ""


def _parse_package_json(path: Path) -> tuple[dict[str, str], dict[str, str], list[str]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {}, {}, []
    deps = {str(k): str(v) for k, v in (data.get("dependencies") or {}).items()}
    dev_deps = {str(k): str(v) for k, v in (data.get("devDependencies") or {}).items()}
    scripts = list((data.get("scripts") or {}).keys())
    return deps, dev_deps, scripts


def _parse_requirements(path: Path) -> list[str]:
    out = []
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                out.append(s)
    except OSError:
        pass
    return out[:150]


def _parse_composer(path: Path) -> dict[str, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        req = {str(k): str(v) for k, v in (data.get("require") or {}).items()}
        req_dev = {str(k): str(v) for k, v in (data.get("require-dev") or {}).items()}
        return {**req, **req_dev}
    except Exception:
        return {}


def scan_workspace(project_root: Path, *, max_files: int = 800) -> dict[str, Any]:
    """Scan a project directory without entering ignored dirs or reading secret files."""
    root = project_root.resolve()
    lang_counts: dict[str, int] = {}
    files_index: list[dict[str, Any]] = []
    config_files: list[str] = []
    entry_points: list[str] = []
    top_dirs: set[str] = set()
    truncated = False

    for cur_root, dirnames, filenames in os.walk(root):
        rel_dir = Path(cur_root).resolve().relative_to(root)
        dirnames[:] = sorted(
            d for d in dirnames if d not in IGNORED_DIRS and not (Path(cur_root) / d).is_symlink()
        )
        if str(rel_dir) == ".":
            top_dirs.update(dirnames)

        for fname in sorted(filenames):
            fpath = Path(cur_root) / fname
            if fpath.is_symlink():
                continue
            rel = str(fpath.relative_to(root)).replace("\\", "/")
            if is_secret_path(rel):
                continue
            if len(files_index) >= max_files:
                truncated = True
                break
            try:
                size = fpath.stat().st_size
            except OSError:
                continue
            lang = detect_language(rel)
            if lang not in ("Text", "Markdown", "JSON", "YAML", "TOML", "XML"):
                lang_counts[lang] = lang_counts.get(lang, 0) + 1
            is_entry = rel in ENTRY_POINT_NAMES or fname in ENTRY_POINT_NAMES
            if is_entry and rel not in entry_points:
                entry_points.append(rel)
            if fname in CONFIG_FILE_NAMES or fname.endswith(".csproj"):
                config_files.append(rel)
            files_index.append({
                "rel_path": rel,
                "language": lang,
                "size_bytes": size,
                "sha256": _file_sha256_short(fpath),
                "is_entry_point": is_entry,
            })
        if truncated:
            break

    # Detect frameworks & dependencies from config files
    dependencies: dict[str, Any] = {}
    frameworks: list[str] = []
    scripts: list[str] = []

    pkg_path = root / "package.json"
    if pkg_path.is_file():
        deps, dev_deps, pkg_scripts = _parse_package_json(pkg_path)
        all_js = {**deps, **dev_deps}
        dependencies["npm"] = all_js
        scripts = pkg_scripts
        if "next" in all_js:
            frameworks.append("Next.js")
        if "react" in all_js:
            frameworks.append("React")
        if "vue" in all_js:
            frameworks.append("Vue")
        if "express" in all_js:
            frameworks.append("Express.js")
        if "tailwindcss" in all_js or "@tailwindcss/vite" in all_js:
            frameworks.append("Tailwind CSS")
        if "vite" in all_js:
            frameworks.append("Vite")
        if "vitest" in all_js:
            frameworks.append("Vitest")
        if "jest" in all_js:
            frameworks.append("Jest")

    comp_path = root / "composer.json"
    if comp_path.is_file():
        cdeps = _parse_composer(comp_path)
        dependencies["composer"] = cdeps
        if "laravel/framework" in cdeps or (root / "artisan").is_file():
            frameworks.append("Laravel")

    req_path = root / "requirements.txt"
    if req_path.is_file():
        rlist = _parse_requirements(req_path)
        dependencies["pip"] = rlist
        joined = " ".join(rlist).lower()
        for pkg, label in (("fastapi", "FastAPI"), ("django", "Django"), ("flask", "Flask"), ("pytest", "pytest")):
            if re.search(rf"\b{pkg}\b", joined) and label not in frameworks:
                frameworks.append(label)

    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        try:
            txt = pyproject.read_text(encoding="utf-8", errors="replace").lower()
            for pkg, label in (("fastapi", "FastAPI"), ("django", "Django"), ("flask", "Flask"), ("pytest", "pytest")):
                if pkg in txt and label not in frameworks:
                    frameworks.append(label)
        except OSError:
            pass

    if (root / "go.mod").is_file() and "Go" not in frameworks:
        frameworks.append("Go Module")
    if any(f.endswith(".csproj") for f in config_files) and "ASP.NET / .NET" not in frameworks:
        frameworks.append(".NET")
    if (root / "pom.xml").is_file() and "Maven / Java" not in frameworks:
        frameworks.append("Maven / Java")

    # Sort languages by count
    sorted_langs = [k for k, _ in sorted(lang_counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    primary_lang = sorted_langs[0] if sorted_langs else "unknown"
    primary_fw = " + ".join(frameworks[:2]) if frameworks else ("None" if primary_lang != "unknown" else "unknown")

    return {
        "primary_language": primary_lang,
        "primary_framework": primary_fw,
        "languages": sorted_langs,
        "language_counts": lang_counts,
        "frameworks": frameworks,
        "dependencies": dependencies,
        "scripts": scripts,
        "entry_points": entry_points[:20],
        "config_files": config_files[:30],
        "top_dirs": sorted(top_dirs),
        "file_count": len(files_index),
        "truncated": truncated,
        "files_index": files_index,
    }
