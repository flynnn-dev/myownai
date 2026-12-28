"""Engineering implementation planner with rich React/TS/Tailwind portfolio & Laravel blueprints."""
from __future__ import annotations

import json
import re
from typing import Any

from ai.planner import parse_model_output
from ai.provider import ChatMessage, ProviderError, ProviderManager

_PLAN_SYSTEM_PROMPT = """You are FLYNN's Software Engineering Planner.
Break the user's development objective into a clear, safe, incremental implementation plan.
Do NOT invent fake execution results or include destructive commands (rm, del, powershell, cmd, force-push).

Return ONLY valid JSON:
{
  "project_name": "<short project name if creating a new project, else empty>",
  "stack": "react-ts-tailwind|python-fastapi|node-express|php-laravel|blank",
  "requirements": ["<clear requirement>"],
  "questions": ["<clarifying question only if essential info is missing>"],
  "architecture": "<concise architecture & folder design>",
  "steps": [{"title": "<step>", "detail": "<what this step produces>"}],
  "proposed_files": [
    {"rel_path": "src/App.tsx", "change_type": "create|update", "summary": "<purpose>"}
  ],
  "proposed_commands": [
    {"argv": ["npm", "run", "build"], "risk_level": 1, "reason": "<why needed>"}
  ]
}"""


def portfolio_blueprint_files(project_name: str = "Developer Portfolio") -> dict[str, str]:
    """Complete, build-ready React + TypeScript + Tailwind CSS portfolio source files."""
    pkg = {
        "name": re.sub(r"[^a-z0-9-]+", "-", project_name.lower()).strip("-") or "flynn-portfolio",
        "private": True,
        "version": "1.0.0",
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
                "lib": ["ES2022", "DOM", "DOM.Iterable"],
                "module": "ESNext",
                "skipLibCheck": True,
                "moduleResolution": "bundler",
                "allowImportingTsExtensions": True,
                "isolatedModules": True,
                "noEmit": True,
                "jsx": "react-jsx",
                "strict": True,
            },
            "include": ["src"],
        }, indent=2) + "\n",
        "index.html": (
            "<!doctype html>\n<html lang=\"en\">\n<head>\n"
            "  <meta charset=\"UTF-8\" />\n"
            "  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" />\n"
            f"  <title>{project_name}</title>\n"
            "</head>\n<body class=\"bg-slate-950 text-slate-100 antialiased\">\n"
            "  <div id=\"root\"></div>\n"
            "  <script type=\"module\" src=\"/src/main.tsx\"></script>\n"
            "</body>\n</html>\n"
        ),
        "src/index.css": "@import \"tailwindcss\";\n\nhtml { scroll-behavior: smooth; }\n",
        "src/main.tsx": (
            "import { StrictMode } from 'react'\n"
            "import { createRoot } from 'react-dom/client'\n"
            "import './index.css'\n"
            "import App from './App.tsx'\n\n"
            "createRoot(document.getElementById('root')!).render(\n"
            "  <StrictMode>\n    <App />\n  </StrictMode>,\n)\n"
        ),
        "src/data/portfolioData.ts": (
            "export interface ProjectItem {\n"
            "  title: string\n"
            "  description: string\n"
            "  tags: string[]\n"
            "  repoUrl: string\n"
            "}\n\n"
            "export const PROJECTS: ProjectItem[] = [\n"
            "  {\n"
            "    title: 'FLYNN AI Assistant',\n"
            "    description: 'Local-first desktop AI operator built with FastAPI, React, TypeScript, Playwright, and SQLite.',\n"
            "    tags: ['Python', 'FastAPI', 'React', 'TypeScript'],\n"
            "    repoUrl: 'https://github.com/example/flynn-ai',\n"
            "  },\n"
            "  {\n"
            "    title: 'Attendance Management System',\n"
            "    description: 'Role-based team attendance platform featuring reporting dashboards and REST APIs.',\n"
            "    tags: ['Laravel', 'React', 'Tailwind CSS', 'MySQL'],\n"
            "    repoUrl: 'https://github.com/example/attendance-app',\n"
            "  },\n"
            "  {\n"
            "    title: 'Cloud Metrics Explorer',\n"
            "    description: 'Interactive telemetry dashboard for real-time CPU, RAM, and deployment health insights.',\n"
            "    tags: ['TypeScript', 'Vite', 'Tailwind CSS'],\n"
            "    repoUrl: 'https://github.com/example/metrics-explorer',\n"
            "  },\n"
            "]\n\n"
            "export const SKILL_GROUPS = [\n"
            "  { category: 'Frontend', items: ['React', 'TypeScript', 'Tailwind CSS', 'Vite', 'HTML & CSS'] },\n"
            "  { category: 'Backend', items: ['Python', 'FastAPI', 'Node.js', 'PHP', 'Laravel'] },\n"
            "  { category: 'Data & Tooling', items: ['SQLite', 'MySQL', 'PostgreSQL', 'Git', 'Automated Testing'] },\n"
            "]\n"
        ),
        "src/components/Navbar.tsx": (
            "export function Navbar() {\n"
            "  return (\n"
            "    <header className=\"sticky top-0 z-20 border-b border-cyan-500/20 bg-slate-950/85 backdrop-blur\">\n"
            "      <nav className=\"mx-auto flex max-w-5xl items-center justify-between px-6 py-4\">\n"
            "        <a href=\"#home\" className=\"text-lg font-bold tracking-tight text-cyan-300\">Portfolio</a>\n"
            "        <div className=\"flex gap-6 text-sm text-slate-300\">\n"
            "          <a href=\"#home\" className=\"hover:text-cyan-300 transition\">Home</a>\n"
            "          <a href=\"#projects\" className=\"hover:text-cyan-300 transition\">Projects</a>\n"
            "          <a href=\"#skills\" className=\"hover:text-cyan-300 transition\">Skills</a>\n"
            "          <a href=\"#contact\" className=\"hover:text-cyan-300 transition\">Contact</a>\n"
            "        </div>\n"
            "      </nav>\n"
            "    </header>\n"
            "  )\n"
            "}\n"
        ),
        "src/components/Hero.tsx": (
            "export function Hero() {\n"
            "  return (\n"
            "    <section id=\"home\" className=\"mx-auto max-w-5xl px-6 py-24\">\n"
            "      <p className=\"text-xs font-semibold uppercase tracking-[0.25em] text-cyan-400\">\n"
            "        Full-Stack Software Engineer\n"
            "      </p>\n"
            "      <h1 className=\"mt-4 text-4xl font-bold tracking-tight text-white sm:text-6xl\">\n"
            "        Building reliable web apps and intelligent tools.\n"
            "      </h1>\n"
            "      <p className=\"mt-6 max-w-2xl text-base leading-relaxed text-slate-300\">\n"
            "        I design and engineer clean, maintainable software using TypeScript, React, Tailwind CSS, Python, and Laravel.\n"
            "      </p>\n"
            "      <div className=\"mt-8 flex flex-wrap gap-3\">\n"
            "        <a href=\"#projects\" className=\"rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 transition\">\n"
            "          View Projects\n"
            "        </a>\n"
            "        <a href=\"#contact\" className=\"rounded-xl border border-cyan-500/40 px-5 py-2.5 text-sm font-semibold text-cyan-200 hover:bg-cyan-500/10 transition\">\n"
            "          Get in Touch\n"
            "        </a>\n"
            "      </div>\n"
            "    </section>\n"
            "  )\n"
            "}\n"
        ),
        "src/components/Projects.tsx": (
            "import { PROJECTS } from '../data/portfolioData'\n\n"
            "export function Projects() {\n"
            "  return (\n"
            "    <section id=\"projects\" className=\"mx-auto max-w-5xl px-6 py-16\">\n"
            "      <h2 className=\"text-2xl font-bold text-white\">Featured Projects</h2>\n"
            "      <div className=\"mt-8 grid gap-6 md:grid-cols-3\">\n"
            "        {PROJECTS.map((project) => (\n"
            "          <article key={project.title} className=\"flex flex-col rounded-2xl border border-slate-800 bg-slate-900/70 p-6 hover:border-cyan-500/40 transition\">\n"
            "            <h3 className=\"text-lg font-semibold text-cyan-200\">{project.title}</h3>\n"
            "            <p className=\"mt-3 flex-1 text-sm leading-relaxed text-slate-300\">{project.description}</p>\n"
            "            <div className=\"mt-4 flex flex-wrap gap-2\">\n"
            "              {project.tags.map((tag) => (\n"
            "                <span key={tag} className=\"rounded-md bg-slate-800 px-2 py-0.5 text-xs text-cyan-300\">{tag}</span>\n"
            "              ))}\n"
            "            </div>\n"
            "          </article>\n"
            "        ))}\n"
            "      </div>\n"
            "    </section>\n"
            "  )\n"
            "}\n"
        ),
        "src/components/Skills.tsx": (
            "import { SKILL_GROUPS } from '../data/portfolioData'\n\n"
            "export function Skills() {\n"
            "  return (\n"
            "    <section id=\"skills\" className=\"mx-auto max-w-5xl px-6 py-16\">\n"
            "      <h2 className=\"text-2xl font-bold text-white\">Technical Skills</h2>\n"
            "      <div className=\"mt-8 grid gap-6 md:grid-cols-3\">\n"
            "        {SKILL_GROUPS.map((group) => (\n"
            "          <div key={group.category} className=\"rounded-2xl border border-slate-800 bg-slate-900/60 p-6\">\n"
            "            <h3 className=\"text-sm font-semibold uppercase tracking-wider text-cyan-300\">{group.category}</h3>\n"
            "            <ul className=\"mt-4 space-y-2 text-sm text-slate-300\">\n"
            "              {group.items.map((item) => (\n"
            "                <li key={item} className=\"flex items-center gap-2\">\n"
            "                  <span className=\"h-1.5 w-1.5 rounded-full bg-cyan-400\" />\n"
            "                  <span>{item}</span>\n"
            "                </li>\n"
            "              ))}\n"
            "            </ul>\n"
            "          </div>\n"
            "        ))}\n"
            "      </div>\n"
            "    </section>\n"
            "  )\n"
            "}\n"
        ),
        "src/components/Contact.tsx": (
            "import { useState, type FormEvent } from 'react'\n\n"
            "export function Contact() {\n"
            "  const [submitted, setSubmitted] = useState(false)\n"
            "  const handleSubmit = (e: FormEvent) => {\n"
            "    e.preventDefault()\n"
            "    setSubmitted(true)\n"
            "  }\n\n"
            "  return (\n"
            "    <section id=\"contact\" className=\"mx-auto max-w-5xl px-6 py-16\">\n"
            "      <div className=\"rounded-2xl border border-cyan-500/25 bg-slate-900/70 p-8\">\n"
            "        <h2 className=\"text-2xl font-bold text-white\">Contact</h2>\n"
            "        <p className=\"mt-2 text-sm text-slate-300\">Send a message regarding collaborations or engineering roles.</p>\n"
            "        {submitted ? (\n"
            "          <p className=\"mt-6 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm text-emerald-200\">\n"
            "            Thank you! Your message has been captured locally (wire to your email or API backend to send).\n"
            "          </p>\n"
            "        ) : (\n"
            "          <form onSubmit={handleSubmit} className=\"mt-6 grid gap-4 sm:grid-cols-2\">\n"
            "            <input required placeholder=\"Your name\" className=\"rounded-xl border border-slate-700 bg-slate-950 px-4 py-2.5 text-sm text-slate-100 outline-none focus:border-cyan-400\" />\n"
            "            <input required type=\"email\" placeholder=\"Email address\" className=\"rounded-xl border border-slate-700 bg-slate-950 px-4 py-2.5 text-sm text-slate-100 outline-none focus:border-cyan-400\" />\n"
            "            <textarea required rows={4} placeholder=\"Message\" className=\"sm:col-span-2 rounded-xl border border-slate-700 bg-slate-950 px-4 py-2.5 text-sm text-slate-100 outline-none focus:border-cyan-400\" />\n"
            "            <div className=\"sm:col-span-2\">\n"
            "              <button type=\"submit\" className=\"rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 transition\">\n"
            "                Send Message\n"
            "              </button>\n"
            "            </div>\n"
            "          </form>\n"
            "        )}\n"
            "      </div>\n"
            "    </section>\n"
            "  )\n"
            "}\n"
        ),
        "src/App.tsx": (
            "import { Contact } from './components/Contact'\n"
            "import { Hero } from './components/Hero'\n"
            "import { Navbar } from './components/Navbar'\n"
            "import { Projects } from './components/Projects'\n"
            "import { Skills } from './components/Skills'\n\n"
            "export default function App() {\n"
            "  return (\n"
            "    <div className=\"min-h-screen bg-slate-950 text-slate-100\">\n"
            "      <Navbar />\n"
            "      <main>\n"
            "        <Hero />\n"
            "        <Projects />\n"
            "        <Skills />\n"
            "        <Contact />\n"
            "      </main>\n"
            "      <footer className=\"border-t border-slate-800 py-8 text-center text-xs text-slate-500\">\n"
            f"        {project_name} · Built with React, TypeScript & Tailwind CSS\n"
            "      </footer>\n"
            "    </div>\n"
            "  )\n"
            "}\n"
        ),
        ".gitignore": "node_modules/\ndist/\n.env\n*.log\n",
        "README.md": (
            f"# {project_name}\n\n"
            "Personal developer portfolio built with **React**, **TypeScript**, **Vite**, and **Tailwind CSS**.\n\n"
            "## Sections\n"
            "- Homepage / Hero\n"
            "- Featured Projects\n"
            "- Technical Skills\n"
            "- Contact Form\n\n"
            "## Run Locally (Windows PowerShell)\n"
            "```powershell\nnpm install\nnpm run dev\n```\n\n"
            "## Typecheck & Production Build\n"
            "```powershell\nnpm run typecheck\nnpm run build\n```\n"
        ),
    }


def _detect_stack(objective: str) -> str:
    low = objective.lower()
    if "laravel" in low:
        return "php-laravel"
    if "fastapi" in low or ("python" in low and "react" not in low):
        return "python-fastapi"
    if "express" in low or ("node" in low and "react" not in low):
        return "node-express"
    if "react" in low or "portfolio" in low or "tailwind" in low:
        return "react-ts-tailwind"
    return "blank"


def _deterministic_plan(objective: str, existing_project: dict[str, Any] | None) -> dict[str, Any]:
    low = objective.lower()
    is_portfolio = "portfolio" in low and ("react" in low or "tailwind" in low or "typescript" in low)
    if is_portfolio:
        bp = portfolio_blueprint_files("Developer Portfolio")
        return {
            "project_name": "Developer Portfolio",
            "stack": "react-ts-tailwind",
            "requirements": [
                "Responsive homepage / hero section",
                "Projects showcase section with technology tags",
                "Categorized technical skills section",
                "Contact section with validated form state",
                "TypeScript strict mode and Tailwind CSS v4 styling",
            ],
            "questions": [],
            "architecture": "Vite + React 19 + TypeScript + Tailwind CSS with modular components under src/components/ and static typed data under src/data/.",
            "steps": [
                {"title": "Create project workspace", "detail": "Initialize directory and register in FLYNN Project Registry"},
                {"title": "Generate source files", "detail": "Write Navbar, Hero, Projects, Skills, Contact, App, config & README"},
                {"title": "Install approved dependencies", "detail": "Run npm install if user approves command execution"},
                {"title": "Validate TypeScript & build", "detail": "Run npm run typecheck and npm run build"},
                {"title": "Generate report", "detail": "Summarize created files, validation results, and run instructions"},
            ],
            "proposed_files": [
                {"rel_path": p, "change_type": "create", "summary": f"Generated {p}", "content": c}
                for p, c in bp.items()
            ],
            "proposed_commands": [
                {"argv": ["npm", "install"], "risk_level": 2, "reason": "Install React, Vite, TypeScript, and Tailwind dependencies"},
                {"argv": ["npm", "run", "typecheck"], "risk_level": 1, "reason": "Verify TypeScript types"},
                {"argv": ["npm", "run", "build"], "risk_level": 1, "reason": "Verify production Vite bundle"},
            ],
        }

    stack = _detect_stack(objective)
    if existing_project:
        return {
            "project_name": existing_project["name"],
            "stack": stack,
            "requirements": [objective],
            "questions": [],
            "architecture": f"Incremental change inside existing {existing_project['language']} ({existing_project['framework']}) project.",
            "steps": [
                {"title": "Inspect project architecture", "detail": "Read targeted files and check Git status"},
                {"title": "Create Git checkpoint", "detail": "Record non-destructive snapshot before changes"},
                {"title": "Apply approved changes", "detail": "Modify files atomically with syntax checks"},
                {"title": "Run tests & build validation", "detail": "Verify no regressions were introduced"},
            ],
            "proposed_files": [],
            "proposed_commands": [],
        }

    return {
        "project_name": "FLYNN Project",
        "stack": stack,
        "requirements": [objective],
        "questions": [],
        "architecture": f"Standard modular {stack} workspace.",
        "steps": [
            {"title": "Create project workspace", "detail": "Initialize project directory & starter skeleton"},
            {"title": "Generate starter files", "detail": "Write configuration, entry point, and README"},
            {"title": "Validate project", "detail": "Run syntax/build checks where tools are installed"},
        ],
        "proposed_files": [],
        "proposed_commands": [],
    }


async def create_engineering_plan(
    manager: ProviderManager | None,
    *,
    objective: str,
    project: dict[str, Any] | None = None,
    architecture: dict[str, Any] | None = None,
    toolchain: dict[str, Any] | None = None,
) -> dict[str, Any]:
    det = _deterministic_plan(objective, project)
    # Use deterministic rich blueprint for React+TS+Tailwind portfolio so every required section & valid config is guaranteed
    if "portfolio" in objective.lower() and ("react" in objective.lower() or "tailwind" in objective.lower()):
        return det

    if manager is None:
        return det

    installed = [t["id"] for t in (toolchain or {}).get("tools", {}).values() if t.get("installed")]
    ctx = (
        f"Objective: {objective}\n"
        f"Existing Project: {project['name'] + ' (' + project['language'] + '/' + project['framework'] + ')' if project else 'None (new project)'}\n"
        f"Architecture Summary: {(architecture or {}).get('summary', 'N/A')}\n"
        f"Installed Tools: {', '.join(installed)}"
    )
    messages: list[ChatMessage] = [
        {"role": "system", "content": _PLAN_SYSTEM_PROMPT},
        {"role": "user", "content": ctx},
    ]
    try:
        res = await manager.complete(messages, json_mode=True)
        data, ok = parse_model_output(res.text)
        if ok and isinstance(data, dict) and data.get("steps"):
            return {
                "project_name": str(data.get("project_name") or det["project_name"]),
                "stack": str(data.get("stack") or det["stack"]),
                "requirements": [str(x) for x in (data.get("requirements") or det["requirements"])],
                "questions": [str(x) for x in (data.get("questions") or [])],
                "architecture": str(data.get("architecture") or det["architecture"]),
                "steps": data["steps"],
                "proposed_files": data.get("proposed_files") if isinstance(data.get("proposed_files"), list) else [],
                "proposed_commands": data.get("proposed_commands") if isinstance(data.get("proposed_commands"), list) else [],
            }
    except ProviderError:
        pass
    return det
