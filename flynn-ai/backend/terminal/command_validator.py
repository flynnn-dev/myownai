"""Structured command validation, allowlisting, executable resolution & risk levels."""
from __future__ import annotations

import hashlib
import json
import re
import shlex
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from workspace.permission_manager import normalize_rel_path

_SHELL_META_RE = re.compile(r"(&&|\|\||;|\||`|\$\(|>|<|\r|\n)")
_SAFE_PKG_RE = re.compile(r"^(?:@[a-zA-Z0-9._-]+/)?[a-zA-Z0-9._-]+(?:[=<>!~^]+[a-zA-Z0-9._\-*]+)?$")

FORBIDDEN_COMMANDS = frozenset({
    "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh", "pwsh.exe",
    "bash", "sh", "zsh", "wsl", "wsl.exe",
    "rm", "del", "erase", "rmdir", "rd", "format", "diskpart",
    "shutdown", "restart-computer", "stop-computer",
    "reg", "net", "sc", "runas", "sudo", "icacls", "takeown",
    "curl", "wget", "iwr", "iex", "invoke-webrequest", "invoke-expression",
    "certutil", "bitsadmin", "msiexec", "taskkill", "wmic", "schtasks",
})

ALLOWED_NPX_TOOLS = frozenset({"tsc", "vitest", "jest", "eslint", "vite", "tailwindcss"})


@dataclass(frozen=True)
class ValidatedCommand:
    logical_argv: tuple[str, ...]
    resolved_argv: tuple[str, ...]
    display: str
    tool: str
    risk_level: int  # 1 = Low, 2 = Moderate, 3 = High
    reason: str
    approval_hash: str


def _compute_hash(project_id: int, argv: list[str]) -> str:
    payload = json.dumps({"project_id": project_id, "argv": argv}, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def parse_command_input(command: str | list[str]) -> list[str]:
    if isinstance(command, list):
        argv = [str(a).strip() for a in command if str(a).strip()]
        if not argv:
            raise ValueError("Command argv list cannot be empty.")
        for part in argv:
            if "\x00" in part or "\n" in part or "\r" in part:
                raise PermissionError("Control characters are forbidden in command arguments.")
        return argv
    if not isinstance(command, str) or not command.strip():
        raise ValueError("Command string cannot be empty.")
    raw = command.strip()
    if _SHELL_META_RE.search(raw):
        raise PermissionError(
            "Shell chaining, piping, redirection, and subshells (&&, ||, ;, |, `, $(, >, <) are blocked."
        )
    try:
        argv = shlex.split(raw, posix=False)
    except ValueError as exc:
        raise ValueError(f"Could not parse command: {exc}") from exc
    if not argv:
        raise ValueError("Parsed command is empty.")
    return [a.strip('"').strip("'") if (len(a) >= 2 and a[0] == a[-1] and a[0] in ('"', "'")) else a for a in argv]


def _resolve_python(project_root: Path) -> str:
    for rel in (".venv/Scripts/python.exe", "venv/Scripts/python.exe"):
        cand = project_root / rel
        if cand.is_file():
            return str(cand)
    return sys.executable


def _resolve_tool(tool: str, project_root: Path) -> str:
    if tool in ("python", "python3"):
        return _resolve_python(project_root)
    if tool == "pip":
        for rel in (".venv/Scripts/pip.exe", "venv/Scripts/pip.exe"):
            cand = project_root / rel
            if cand.is_file():
                return str(cand)
    path = shutil.which(tool)
    if not path:
        raise FileNotFoundError(f"Development tool '{tool}' is not installed or not in PATH.")
    return path


def _validate_pkg_args(args: list[str]) -> bool:
    for a in args:
        if a.startswith(("http://", "https://", "git+", "file://", "--index-url", "--extra-index-url")):
            return False
        if a.startswith("-"):
            if a not in ("-r", "--save-dev", "-D", "--no-audit", "--no-fund", "--prefer-offline", "--silent"):
                return False
            continue
        if not _SAFE_PKG_RE.match(a) and not a.endswith(".txt"):
            return False
    return True


def validate_command(
    project_id: int,
    project_root: Path,
    command: str | list[str],
) -> ValidatedCommand:
    """Validate command against FLYNN's structured dev tool allowlist and classify risk."""
    argv = parse_command_input(command)
    tool_raw = Path(argv[0]).name.lower()
    tool = tool_raw.removesuffix(".exe").removesuffix(".cmd").removesuffix(".bat")
    args = argv[1:]

    if tool_raw in FORBIDDEN_COMMANDS or tool in FORBIDDEN_COMMANDS:
        raise PermissionError(f"Command '{argv[0]}' is forbidden in FLYNN's controlled terminal.")

    risk = 1
    reason = "Read-only or safe validation command."
    resolved_argv: list[str]

    if tool in ("python", "python3"):
        py = _resolve_python(project_root)
        if not args:
            raise PermissionError("Interactive Python REPL is not allowed.")
        if args[0] in ("-c", "-e", "--eval"):
            raise PermissionError("Inline arbitrary Python execution ('-c') is blocked.")
        if args == ["--version"] or args == ["-V"]:
            risk, reason = 1, "Check Python version."
        elif len(args) >= 2 and args[0] == "-m" and args[1] in ("unittest", "pytest", "py_compile"):
            risk, reason = 1, f"Run Python module '{args[1]}'."
        elif len(args) >= 3 and args[0] == "-m" and args[1] == "pip":
            sub = args[2].lower()
            if sub in ("list", "show", "check", "freeze"):
                risk, reason = 1, f"Inspect Python packages ({sub})."
            elif sub == "install":
                if not _validate_pkg_args(args[3:]):
                    raise PermissionError("Unsafe pip install arguments or external URL blocked.")
                risk, reason = 2, "Install approved Python dependencies."
            else:
                raise PermissionError(f"pip subcommand '{sub}' is not allowed.")
        elif len(args) >= 1 and args[0].endswith(".py"):
            rel = normalize_rel_path(args[0])
            cand = (project_root / rel).resolve()
            if project_root.resolve() not in cand.parents:
                raise PermissionError("Python script must reside inside the registered project workspace.")
            risk, reason = 2, f"Execute project Python script '{rel}'."
        else:
            raise PermissionError("Only --version, -m unittest/pytest/py_compile, -m pip, or workspace scripts are permitted.")
        resolved_argv = [py, *args]

    elif tool == "pip":
        if not args:
            raise ValueError("pip requires a subcommand.")
        sub = args[0].lower()
        if sub in ("--version", "-V", "list", "show", "check", "freeze"):
            risk, reason = 1, f"Inspect Python packages ({sub})."
        elif sub == "install":
            if not _validate_pkg_args(args[1:]):
                raise PermissionError("Unsafe pip install arguments or external URL blocked.")
            risk, reason = 2, "Install approved Python dependencies."
        else:
            raise PermissionError(f"pip subcommand '{sub}' is not allowed.")
        resolved_argv = [_resolve_python(project_root), "-m", "pip", *args]

    elif tool == "pytest":
        risk, reason = 1, "Run pytest test suite."
        exe = shutil.which("pytest")
        if exe:
            resolved_argv = [exe, *args]
        else:
            resolved_argv = [_resolve_python(project_root), "-m", "pytest", *args]

    elif tool == "node":
        if not args:
            raise PermissionError("Interactive Node.js REPL is not allowed.")
        if args[0] in ("-e", "--eval", "-p", "--print"):
            raise PermissionError("Inline arbitrary Node.js execution ('-e'/'-p') is blocked.")
        if args[0] in ("--version", "-v"):
            risk, reason = 1, "Check Node.js version."
        elif args[0] in ("--check", "-c") and len(args) >= 2:
            rel = normalize_rel_path(args[1])
            risk, reason = 1, f"Syntax-check JS file '{rel}'."
        elif args[0] == "--test":
            risk, reason = 1, "Run Node.js built-in test runner."
        else:
            raise PermissionError("Only node --version, --check <file>, or --test are allowed.")
        resolved_argv = [_resolve_tool("node", project_root), *args]

    elif tool in ("npm", "pnpm"):
        if not args:
            raise ValueError(f"{tool} requires a subcommand.")
        sub = args[0].lower()
        if sub in ("--version", "-v", "ls", "list", "test", "audit", "outdated"):
            risk, reason = 1, f"Run {tool} {sub}."
        elif sub == "run" and len(args) >= 2:
            script = args[1]
            if script in ("build", "typecheck", "test", "lint", "check", "preview"):
                risk, reason = 1, f"Run {tool} script '{script}'."
            else:
                risk, reason = 2, f"Run custom {tool} script '{script}'."
        elif sub in ("install", "i", "ci"):
            if len(args) == 1 or (len(args) >= 2 and all(a.startswith("-") for a in args[1:])):
                risk, reason = 2, f"Install declared project dependencies ({tool} {sub})."
            else:
                if not _validate_pkg_args(args[1:]):
                    raise PermissionError(f"Unsafe {tool} package specifier or remote URL blocked.")
                risk, reason = 3, f"Add/install external packages via {tool} {sub}."
        elif sub in ("uninstall", "remove", "publish"):
            risk, reason = 3, f"High-risk {tool} operation: {sub}."
        else:
            raise PermissionError(f"{tool} subcommand '{sub}' is not in the allowlist.")
        resolved_argv = [_resolve_tool(tool, project_root), *args]

    elif tool == "npx":
        if not args or args[0].lower() not in ALLOWED_NPX_TOOLS:
            raise PermissionError(f"npx is restricted to: {', '.join(sorted(ALLOWED_NPX_TOOLS))}.")
        risk, reason = 1, f"Run approved dev tool '{args[0]}' via npx."
        resolved_argv = [_resolve_tool("npx", project_root), *args]

    elif tool == "php":
        if not args:
            raise PermissionError("Interactive PHP mode is not allowed.")
        if args[0] in ("-r", "--run"):
            raise PermissionError("Inline arbitrary PHP execution ('-r') is blocked.")
        if args[0] in ("-v", "--version"):
            risk, reason = 1, "Check PHP version."
        elif args[0] == "-l" and len(args) >= 2:
            normalize_rel_path(args[1])
            risk, reason = 1, f"Lint PHP file '{args[1]}'."
        elif args[0] == "artisan":
            sub = args[1].lower() if len(args) >= 2 else "list"
            if sub in ("--version", "test", "about", "route:list", "config:clear", "cache:clear", "view:clear", "list"):
                risk, reason = 1, f"Run php artisan {sub}."
            elif sub.startswith("make:"):
                risk, reason = 2, f"Generate Laravel scaffold ({sub})."
            elif sub.startswith(("migrate", "db:")):
                risk, reason = 3, f"Database migration/command ({sub}) requires explicit approval."
            else:
                raise PermissionError(f"php artisan '{sub}' is not allowed.")
        else:
            raise PermissionError("Only php -v, php -l <file>, and approved php artisan commands are permitted.")
        resolved_argv = [_resolve_tool("php", project_root), *args]

    elif tool == "composer":
        if not args:
            raise ValueError("composer requires a subcommand.")
        sub = args[0].lower()
        if sub in ("--version", "-V", "validate", "test", "show", "check-platform-reqs"):
            risk, reason = 1, f"Run composer {sub}."
        elif sub in ("install", "dump-autoload"):
            risk, reason = 2, f"Run composer {sub}."
        elif sub in ("require", "update", "remove"):
            risk, reason = 3, f"Modify PHP dependencies ({sub})."
        else:
            raise PermissionError(f"composer subcommand '{sub}' is not allowed.")
        resolved_argv = [_resolve_tool("composer", project_root), *args]

    elif tool == "git":
        if not args:
            raise ValueError("git requires a subcommand.")
        sub = args[0].lower()
        if sub in ("--version", "status", "diff", "log", "remote", "rev-parse", "show", "ls-files"):
            risk, reason = 1, f"Inspect Git repository ({sub})."
        elif sub == "branch":
            if any(flag in args[1:] for flag in ("-d", "-D", "--delete")):
                risk, reason = 3, "Delete Git branch requires explicit approval."
            elif len(args) == 1 or args[1] in ("-a", "-r", "-l", "--list", "--show-current"):
                risk, reason = 1, "List Git branches."
            else:
                risk, reason = 2, "Create Git branch."
        elif sub in ("init", "add", "checkout", "switch", "stash"):
            risk, reason = 2, f"Modify local Git state ({sub})."
        elif sub in ("commit", "push", "merge", "clone", "reset", "rebase"):
            if sub == "push" and any(f in args[1:] for f in ("--force", "-f", "--force-with-lease")):
                raise PermissionError("Force-pushing to Git remotes is blocked.")
            risk, reason = 3, f"High-risk Git operation ({sub}) requires explicit approval."
        else:
            raise PermissionError(f"git subcommand '{sub}' is not allowed.")
        resolved_argv = [_resolve_tool("git", project_root), *args]

    elif tool == "dotnet":
        sub = args[0].lower() if args else "--version"
        if sub in ("--version", "build", "test"):
            risk, reason = 1, f"Run dotnet {sub}."
        elif sub == "restore":
            risk, reason = 2, "Restore .NET packages."
        else:
            raise PermissionError(f"dotnet subcommand '{sub}' is not allowed.")
        resolved_argv = [_resolve_tool("dotnet", project_root), *args]

    elif tool == "go":
        sub = args[0].lower() if args else "version"
        if sub in ("version", "test", "build", "vet"):
            risk, reason = 1, f"Run go {sub}."
        else:
            raise PermissionError(f"go subcommand '{sub}' is not allowed.")
        resolved_argv = [_resolve_tool("go", project_root), *args]

    elif tool == "docker":
        sub = args[0].lower() if args else "--version"
        if sub in ("--version", "ps") or (sub == "compose" and len(args) >= 2 and args[1] == "ps"):
            risk, reason = 1, f"Inspect Docker ({sub})."
        elif sub in ("build", "compose"):
            risk, reason = 3, f"Docker operation ({sub}) requires explicit approval."
        else:
            raise PermissionError(f"docker subcommand '{sub}' is not allowed.")
        resolved_argv = [_resolve_tool("docker", project_root), *args]

    else:
        raise PermissionError(
            f"Tool '{tool}' is not in FLYNN's approved development command registry."
        )

    display = " ".join(argv)
    return ValidatedCommand(
        logical_argv=tuple(argv),
        resolved_argv=tuple(resolved_argv),
        display=display,
        tool=tool,
        risk_level=risk,
        reason=reason,
        approval_hash=_compute_hash(project_id, argv),
    )
