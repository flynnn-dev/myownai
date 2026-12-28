# FLYNN AI — Personal Windows AI Desktop Assistant (Stage 6 Ultimate)

**FLYNN** is a local-first personal Windows AI desktop operator built with **Python**, **FastAPI**, **WebSockets + SSE**, **React + TypeScript + Tailwind CSS**, **SQLite**, **PyAutoGUI**, **Windows UI Automation**, **Playwright**, the official **Google GenAI SDK** (`google-genai`), and **Ollama**.

Stage 6 Ultimate (`v6.0.0`) preserves all **Stages 1–5** capabilities while adding:
- **Core Intelligence & Centralized Gemini Architecture (`backend/intelligence/`, `backend/ai/gemini_sdk.py`)**: Observe → Understand → Plan → Validate → Act → Verify → Learn loop, SSE streaming (`POST /api/chat/stream`), retry with exponential backoff for transient errors, usage logging (`gemini_usage_logs`), model capability inspection, and configurable personality/interaction modes.
- **Advanced Voice System (`backend/voice/`)**: Explicit microphone permission sessions, `turn_based_streaming` vs `live_bidi` honest capability reporting, VAD PCM/WAV energy analysis, opt-in wake word, Gemini multimodal audio STT / Whisper fallback, Browser/Windows SAPI/Gemini TTS, device selection, and immediate interruption.
- **Multimodal Perception (`backend/multimodal/`)**: Magic-byte-validated uploads with explicit cloud disclosure before sending images, PDFs (`pypdf`), DOCX (`python-docx`), code/text, audio, and `ffmpeg`-sampled video frames (auto-expiring disk storage, no blobs in SQLite).
- **Screen Intelligence (`backend/screen/`)**: On-demand desktop/window/region capture, UIA-first control recognition, UIA + Gemini Vision OCR, grounded coordinate mapping (blocking low-confidence sensitive actions), and one-click stop-sharing cleanup.
- **Context Engine & Long-Term Memory (`backend/context/`, `backend/memory/long_term.py`)**: Ambiguity-aware reference resolution, permission-scoped context snapshots, hybrid semantic (`gemini-embedding-001` + deterministic hash fallback) & keyword memory retrieval, deduplication, conflict detection, approval gates, secret blocking, TTL expiry, and JSON/Markdown export.
- **Multi-Agent Orchestration & Self-Evaluation (`backend/agents/`, `backend/evaluation/`)**: 8 specialized agents with tool allowlists, bounded delegation depth, cycle prevention, tool budgets, parameter-hash approvals, objective evidence collection, failure classification, idempotent retry policy, and safe recovery planning.
- **Proactive Intelligence & GPU/Resource Management (`backend/proactive/`, `backend/computer/system_monitor.py`)**: Explicit event subscriptions (automation failures, schedules, build failures, watched app crashes, long commands, approved folders), quiet hours, custom rules, `nvidia-smi` GPU telemetry, concurrency semaphores, and periodic cleanup.
- **Ultimate Intelligence Frontend (`IntelligenceWorkspace.tsx`)**: 7 live sub-tabs (**Voice**, **Multimodal**, **Screen Intel**, **Agents**, **Long-Term Memory**, **Notifications**, **Intelligence**), header unread bell, GPU monitor card, and live SSE streaming + Multi-Agent `Orch` toggles in chat.

---

## Architecture Overview

```text
flynn-ai/
├── backend/
│   ├── main.py                # FastAPI entrypoint, WebSocket loop wiring & SPA serving
│   ├── config.py              # Environment-variable configuration loader
│   ├── database.py            # SQLite WAL persistence (Stages 1-5 incl. 9 automation tables)
│   ├── security.py            # Localhost-only HTTP/WS security, origin checks & session token
│   ├── requirements.txt       # Python dependencies (includes beautifulsoup4, fpdf2, playwright)
│   ├── ai/                    # OpenAI, Ollama, Hybrid ProviderManager & Stage 1 planner
│   ├── vision/                # Stage 2 Desktop Vision Engine
│   │   ├── image_processor.py # AI resizing, screen-coordinate mapping & diff detection
│   │   ├── ui_detector.py     # Windows UI Automation element detection
│   │   ├── screen_context.py  # Active window, UI elements & browser state snapshot
│   │   ├── visual_memory.py   # SQLite observation persistence & pruning
│   │   └── screenshot_analyzer.py # Structured visual understanding (UIA + VLM)
│   ├── agent/                 # Stage 2 Autonomous Agent Engine
│   │   ├── task_state.py      # Statuses (PENDING..CANCELLED), risk levels & pause/stop control
│   │   ├── task_validator.py  # Schema validation, SHA-256 parameter hashing & risk classification
│   │   ├── planner.py         # Multi-step goal planner with desktop & memory context
│   │   ├── recovery.py        # Self-correction strategies (focus, app reuse, UIA re-locate, browser wait)
│   │   ├── executor.py        # OBSERVE -> ACT -> VERIFY -> RECOVER loop
│   │   └── task_manager.py    # Approval enforcement, lifecycle & WebSocket hub
│   ├── browser/               # Stage 3 Dedicated Browser Automation Engine
│   │   ├── browser_manager.py # Managed Playwright worker thread, isolated/persistent lifecycle
│   │   ├── browser_session.py # Local profile directory & Chrome/Edge/Chromium launch
│   │   ├── browser_security.py# SSRF protection, domain allowlist, executable & CAPTCHA detection
│   │   ├── navigation.py      # Safe URL navigation, back, forward, refresh
│   │   ├── tab_manager.py     # List, create, switch, and close tabs
│   │   ├── interaction.py     # Semantic ARIA/label DOM interaction & submit confirmation gate
│   │   ├── page_reader.py     # Headings, clean text, tables, links & metadata extraction
│   │   ├── screenshot.py      # Browser viewport/full-page screenshots
│   │   └── download_manager.py# Controlled local downloads with executable confirmation
│   ├── research/              # Stage 3 Web Research & Comparison Engine
│   │   ├── search_engine.py   # Query generation, Tavily/Brave/Serper/SearXNG/open_public + cache
│   │   ├── source_collector.py# URL normalization, deduplication & Playwright content capture
│   │   ├── content_extractor.py # Structured HTML parsing & deterministic reliability classification
│   │   ├── citation_manager.py# Claim-to-source index validation (zero fabricated links)
│   │   ├── research_analyzer.py # Grounded synthesis & entity comparison matrix ("Unavailable" guard)
│   │   ├── report_generator.py# Markdown, HTML & PDF cited report export
│   │   └── research_manager.py# Async pipeline orchestration & WebSocket status broadcasts
│   ├── workspace/             # Stage 4 Project Workspace Manager (permissions, scanner, reader, writer, diffs)
│   ├── terminal/              # Stage 4 Controlled Terminal Runner (validator, restricted env, streaming, history)
│   ├── git/                   # Stage 4 Git & GitHub Integration (status, checkpoints, branches, diff, commit, push)
│   ├── testing/               # Stage 4 Automated Testing & Build Validation
│   ├── debugger/              # Stage 4 Intelligent Debugging Engine (logs, traces, root cause, approved patches)
│   ├── developer/             # Stage 4 Software Engineering Agent (planner, generator, reviewer, memory, docs)
│   ├── automation/            # Stage 5 Automation Engine (planner, executor, workflows, scheduler, recovery, monitor, history, validator)
│   ├── files/                 # Stage 5 Approved-workspace File Manager Agent (search, duplicates, organize, backup/undo, summarize)
│   ├── apps/                  # Stage 5 Windows Application Automation & Profiles
│   ├── clipboard_assistant/   # Stage 5 Opt-in Consent-Gated Clipboard Assistant
│   ├── computer/              # Windows mouse, keyboard, apps, clipboard, verifier & browser facade
│   ├── api/                   # system, chat, actions, memory, vision, agent, browser, research, developer & automation routers
│   ├── memory/                # conversation, settings, tasks, agent_memory & personal_memory
│   └── tests/                 # Stages 1-5 + live Playwright UI E2E tests
├── frontend/
│   └── src/
│       ├── components/        # Includes DeveloperWorkspace, ProjectManagerPanel, CodeEditorPanel, DevAgentPanel, TerminalMonitorPanel, TestingCenterPanel, GitManagerPanel
│       ├── hooks/             # useVoice.ts, useAgentSocket.ts
│       ├── pages/DashboardPage.tsx
│       └── services/api.ts
├── start.ps1                  # One-command Windows PowerShell launcher
├── .env.example               # Documented environment variables template
└── .gitignore
```

---

## Installation (Windows PowerShell)

```powershell
# 1. Create and activate Python virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install backend dependencies (includes uiautomation, pywinauto, playwright, websockets)
pip install --upgrade pip
pip install -r backend\requirements.txt

# (Optional) If neither Google Chrome nor Microsoft Edge is installed, install Playwright Chromium:
playwright install chromium

# 3. Install frontend dependencies and build the production dashboard
cd frontend
npm install
npm run build
cd ..

# 4. Create your environment file
Copy-Item .env.example .env
```

Edit `.env` to add `OPENAI_API_KEY` for Cloud Mode / vision / Whisper fallback, and/or pull a local Ollama model (`ollama pull llama3.2`).

### Stage 3 Search & Browser Environment Variables

- **Search Providers**: Set `FLYNN_SEARCH_PROVIDER` (`auto`, `tavily`, `brave`, `serper`, `searxng`, or `open_public`). Configure `TAVILY_API_KEY`, `BRAVE_SEARCH_API_KEY`, `SERPER_API_KEY`, or `SEARXNG_URL` for full web search; when none are set, `open_public` uses open Wikipedia and GitHub public APIs. Search results cache in SQLite (`FLYNN_SEARCH_CACHE_TTL`, default `600` seconds).
- **Browser Profiles, Downloads & Reports**: `FLYNN_BROWSER_PROFILE_DIR` (persistent manual login profiles), `FLYNN_DOWNLOAD_DIR` (controlled file downloads), `FLYNN_REPORT_DIR` (exported `.md`/`.html`/`.pdf` reports), and `FLYNN_ALLOW_LOCAL_BROWSER` (keep `false` outside local test harnesses so SSRF blocking stays active).

---

## Running FLYNN

```powershell
# Production single-server mode (http://127.0.0.1:8000)
.\start.ps1

# Or Vite hot-reload development mode (http://127.0.0.1:5173 + backend :8000)
.\start.ps1 -Dev
```

---

## Stage 2 API & WebSocket Endpoints

| Endpoint | Purpose |
| --- | --- |
| `GET /api/vision/screenshot` | Capture resized desktop screenshot + UI Automation elements & active window |
| `POST /api/vision/analyze` | Analyze desktop UI + store observation in SQLite (`observations`) |
| `POST /api/agent/plan` | Plan a multi-step autonomous task from natural language + desktop context |
| `POST /api/agent/start` | Start executing an approved autonomous task |
| `GET /api/agent/tasks` | List autonomous tasks and executor state |
| `GET /api/agent/tasks/{task_id}` | Get full task details, steps, observations, and logs |
| `POST /api/agent/tasks/{task_id}/approve` | Approve steps (`approve_high_risk` required for Level 3) |
| `POST /api/agent/tasks/{task_id}/reject` | Reject a waiting or pending task |
| `POST /api/agent/tasks/{task_id}/pause` | Pause execution cleanly between steps |
| `POST /api/agent/tasks/{task_id}/resume` | Resume a paused task |
| `POST /api/agent/tasks/{task_id}/stop` | Immediately cancel execution |
| `GET /api/agent/tasks/{task_id}/logs` | Retrieve `OBSERVE / PLAN / ACT / VERIFY / RECOVER` logs |
| `WS /ws/agent?token=...` | Authenticated live WebSocket stream for task, research, and download updates |

---

## Stage 3 Browser & Research API Endpoints

| Endpoint | Purpose |
| --- | --- |
| `GET /api/browser/status` / `POST /api/browser/launch` / `POST /api/browser/close` | Inspect, launch (ephemeral or local persistent profile), or close Playwright browser |
| `POST /api/browser/navigate` | Validate URL (SSRF + allowlist) and navigate active tab |
| `GET /api/browser/tabs` / `POST /api/browser/tabs/new` / `switch` / `close` | List, open, switch, and close browser tabs |
| `GET /api/browser/page` / `GET /api/browser/screenshot` | Extract page text, headings, tables, links, metadata, or viewport screenshot |
| `POST /api/browser/interact` | Semantic DOM click, fill, select, scroll, back, forward, refresh, screenshot, approved submit |
| `POST /api/browser/download` / `GET /api/browser/downloads` | Safe file download into local workspace (explicit confirmation for executables) |
| `GET /api/research/providers` | Report configured search providers (`tavily`, `brave`, `serper`, `searxng`, `open_public`) |
| `POST /api/research/start` / `POST /api/research/compare` | Run cited web research or multi-source entity comparison workflow |
| `GET /api/research/tasks` / `GET /api/research/tasks/{id}` / `sources` / `cancel` | Inspect progress, inspect collected sources, or cancel an active research run |
| `GET /api/research/reports` / `POST /api/research/reports/export` / `download` | Export or download cited Markdown, HTML, and PDF research reports |

---

## Stage 4 Developer Workspace API Endpoints

| Endpoint | Purpose |
| --- | --- |
| `GET /api/developer/toolchain` | Detect installed Windows dev tools and versions |
| `GET /api/developer/projects` / `POST register` / `POST create` / `GET/DELETE /{id}` | Manage authorized project registry & scaffold starter workspaces |
| `GET /api/developer/projects/{id}/files` / `GET file` / `POST file/create` / `PUT file/update` | Browse tree, search code, read/create/edit files with secret exclusion & diffs |
| `POST /api/developer/projects/{id}/file/rename` / `POST folder/create` / `POST docs/readme` | Organize project folders/files and generate grounded README documentation |
| `POST /api/developer/analyze` | Scan project, update SQLite index & save architecture memory |
| `POST /api/developer/tasks` / `GET tasks` / `POST approve` / `POST cancel` | Plan, review, approve, execute, and cancel autonomous coding tasks |
| `POST /api/developer/commands/execute` / `cancel` / `GET history` | Run allowlisted commands with approvals, timeouts & WebSocket streaming |
| `POST /api/developer/tests/run` / `GET history` | Run real unit/integration tests and build/syntax validation |
| `POST /api/developer/review` | Run static + AI code review (`CRITICAL`..`INFORMATIONAL`) |
| `POST /api/developer/debug/analyze` / `POST {id}/apply` / `GET history` | Parse logs/traces, diagnose root cause, apply approved patches & verify |
| `GET /api/developer/git/status` / `diff` / `POST branch` / `checkpoint` / `commit` / `push` | Safe Git inspection, non-destructive checkpoints & approved commits/pushes |
| `GET /api/developer/memory/{id}` / `PUT preferences` | Inspect/update strictly project-isolated engineering memory |

### Stage 4 Environment Variables
- `FLYNN_PROJECTS_ROOT`: Default directory where FLYNN creates new projects (`./projects`).
- `FLYNN_DEV_ALLOWED_ROOTS`: Optional semicolon-separated root allowlist for workspace registration.
- `FLYNN_DEV_COMMAND_TIMEOUT`: Default controlled command timeout in seconds (`180`).
- `FLYNN_DEV_MAX_FILE_BYTES`: Max readable source file size (`512000`).
- `FLYNN_DEV_MAX_DEBUG_RETRIES`: Max automatic debugging patch attempts per session (`2`).

---

## Stage 5 Automation & Productivity API Endpoints

| Endpoint | Purpose |
| --- | --- |
| `POST/GET /api/automation/tasks` / `approve` / `reject` / `pause` / `resume` / `cancel` | Plan, approve (hash-bound), run, pause/resume, or cancel multi-step automations |
| `POST /api/automation/executions/{id}/undo` / `GET /api/automation/logs` | Undo reversible file operations & inspect full audit/activity logs |
| `GET/POST/PUT/DELETE /api/workflows` / `POST /{id}/run` | Reusable workflows with triggers, conditions & enabled toggle |
| `GET/POST/PUT/DELETE /api/scheduler/tasks` / `POST /{id}/run-now` | Timezone-aware persistent scheduling (`once`/`daily`/`weekly`/`monthly`/`custom_interval`) |
| `GET/POST/DELETE /api/files/workspaces` | Manage explicitly approved automation folders |
| `GET /api/files/search` / `duplicates` / `sizes` / `POST organize` / `summarize` / `operation` | Safe file search, SHA-256 duplicates, backup-backed organization & PDF/text summaries |
| `GET /api/apps/running` / `installed` / `POST launch` / `close` / `focus` / `profiles` | Process monitoring, allowlisted launch, confirmed close & app profiles |
| `GET /api/clipboard/status` / `PUT settings` / `POST process` | Opt-in consent-gated clipboard assistant (disabled by default) |
| `GET/POST/PUT/DELETE /api/memory/preferences` | Searchable categorized personal memory rejecting secrets |

### Stage 5 Environment Variables
- `FLYNN_AUTOMATION_WORKSPACES`, `FLYNN_AUTOMATION_BACKUP_DIR`, `FLYNN_TIMEZONE`, `FLYNN_RATE_LIMIT_RPM`, `FLYNN_CLIPBOARD_ENABLED`.

---

## Stage 6 Ultimate API Endpoints (`v6.0.0`)

| Endpoint | Purpose |
| --- | --- |
| `POST /api/chat/stream` | SSE streaming Intelligence Core responses (`context`, `agent`, `chunk`, `evaluation`, `done`) |
| `GET /api/voice/capabilities` / `POST session/start` / `stop` / `GET status` | Honest voice transport reporting & explicit mic-permission session lifecycle |
| `POST /api/voice/transcribe` / `speak` / `interrupt` / `wake-check` / `GET/PUT settings` | STT (Gemini/Whisper), TTS (Browser/SAPI/Gemini), interruption & wake-word config |
| `POST /api/multimodal/upload` / `analyze` / `compare` / `GET assets` / `DELETE` / `POST cleanup` | Validated multimodal uploads with mandatory cloud disclosure gate |
| `GET /api/screen/status` / `windows` / `POST capture` / `analyze` / `stop-sharing` | On-demand desktop/window/region capture, UIA+OCR analysis & cache clear |
| `GET /api/context/current` / `GET/PUT settings` / `DELETE snapshots` | Permission-scoped context resolution & ambiguity detection |
| `GET/POST /api/memory` / `GET search` / `export` / `GET/PUT privacy` / `PUT/DELETE /{id}` | Semantic + keyword long-term memory with dedup, conflict & secret guards |
| `GET /api/agents` / `PUT /{id}` / `POST execute` / `executions` / `approve` / `cancel` / `delegations` / `evaluations` | 8 specialized agents with bounded delegation & objective evaluations |
| `GET /api/notifications` / `POST read` / `DELETE /{id}` / `GET/PUT settings` / `POST rules` / `check` | Explicit proactive notifications with quiet hours & custom rules |
| `GET /api/system/resources` / `POST /api/system/cleanup` | Hardware/GPU telemetry, Gemini usage stats & manual temp cleanup |

### Stage 6 Environment Variables
- `FLYNN_MULTIMODAL_DIR`, `FLYNN_MULTIMODAL_MAX_MB`, `FLYNN_MULTIMODAL_RETENTION_MINUTES`, `GEMINI_EMBED_MODEL`, `GEMINI_TTS_MODEL`, `FLYNN_MAX_AGENT_DEPTH`, `FLYNN_MAX_AGENT_TOOL_CALLS`, `FLYNN_MAX_AGENT_TIMEOUT`, `FLYNN_MAX_CONCURRENT_MULTIMODAL`, `FLYNN_PROACTIVE_POLL_INTERVAL`, `FLYNN_RESOURCE_CLEANUP_INTERVAL`.

---

## Security & Approval Tiers

- **Level 1 — Low Risk**: Opening allowlisted apps, observing/analyzing screen, verifying files/apps, reading websites.
- **Level 2 — Moderate Risk**: Typing text, pressing non-destructive shortcuts, clicking/resizing windows, clipboard access, filling non-sensitive web fields.
- **Level 3 — High Risk**: Destructive shortcuts (`Alt+F4`, `Ctrl+W`, `Shift+Delete`, `Delete`), form submissions (`browser_submit`), and purchase actions — always require separate explicit user confirmation.
- **Parameter-Bound Approval**: Every approved step saves a SHA-256 hash of `(action_type, params)`. If any parameter changes before execution, FLYNN refuses to run until re-approved.
- **Untrusted Input Isolation**: Webpage text, UI Automation labels, screenshots, and historical task summaries are explicitly tagged as untrusted data and never treated as trusted system instructions.
- **Emergency Stop**: Always available via the header **Emergency Stop** button, global Windows hotkey **`Ctrl+Alt+Esc`** (or fallback `Ctrl+Shift+F12`), or moving the cursor to a screen corner (PyAutoGUI fail-safe).

---

## Running Automated Tests

```powershell
# All Stages 1-6 + Playwright UI E2E tests
.\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v

# Frontend TypeScript check & production build
cd frontend
npm run typecheck
npm run build
```
