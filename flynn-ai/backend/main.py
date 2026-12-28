"""FLYNN AI - backend entry point.

Run (from the project root):
    .\\.venv\\Scripts\\python.exe backend\\main.py
"""
from __future__ import annotations

import asyncio
import logging
import sys
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import computer  # noqa: E402,F401  (sets DPI awareness before anything else touches the screen)
from config import VERSION, config  # noqa: E402

config.log_dir.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        RotatingFileHandler(config.log_dir / "flynn.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"),
    ],
)
log = logging.getLogger("flynn")

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from agent.executor import agent_executor  # noqa: E402
from agent.task_manager import ws_hub  # noqa: E402
from agents.execution_manager import agent_execution_manager  # noqa: E402
from automation.executor import automation_executor  # noqa: E402
from automation.scheduler import task_scheduler  # noqa: E402
from automation.workflow_manager import workflow_manager  # noqa: E402
from api import actions as actions_api  # noqa: E402
from api import agent as agent_api  # noqa: E402
from api import agents as agents_api  # noqa: E402
from api import automation as automation_api  # noqa: E402
from api import browser as browser_api  # noqa: E402
from api import chat as chat_api  # noqa: E402
from api import context_memory as context_memory_api  # noqa: E402
from api import developer as developer_api  # noqa: E402
from api import memory as memory_api  # noqa: E402
from api import multimodal as multimodal_api  # noqa: E402
from api import notifications as notifications_api  # noqa: E402
from api import research as research_api  # noqa: E402
from api import screen as screen_api  # noqa: E402
from api import system as system_api  # noqa: E402
from api import vision as vision_api  # noqa: E402
from api import voice as voice_api  # noqa: E402
from browser.browser_manager import browser_manager  # noqa: E402
from computer.emergency import EmergencyHotkey  # noqa: E402
from computer.executor import executor  # noqa: E402
from computer.system_monitor import monitor  # noqa: E402
from database import db  # noqa: E402
from intelligence.resource_manager import resource_cleaner  # noqa: E402
from memory.conversation import conversations  # noqa: E402
from memory.tasks import tasks  # noqa: E402
from proactive.monitor import proactive_monitor  # noqa: E402
from security import security_middleware  # noqa: E402
from terminal.command_manager import command_manager  # noqa: E402
from voice.interruption import voice_interruption  # noqa: E402


def on_task_finished(task_id: int) -> None:
    """Write the execution outcome back into the conversation so the AI knows what happened."""
    task = tasks.get(task_id)
    if not task or not task.get("conversation_id"):
        return
    lines = []
    for a in task["actions"]:
        mark = {"completed": "done", "failed": "FAILED", "stopped": "STOPPED", "cancelled": "skipped"}.get(
            a["status"], a["status"])
        detail = a.get("result") or a.get("error") or ""
        lines.append(f"{a['position'] + 1}. {a['description']} - {mark}" + (f" ({detail})" if detail else ""))
    head = {"completed": "completed successfully", "failed": "failed", "stopped": "was stopped"}.get(
        task["status"], task["status"])
    note = f"Task #{task_id} {head}." + (f" Error: {task['error']}" if task.get("error") else "")
    conversations.add_message(task["conversation_id"], "system", note + "\n" + "\n".join(lines), task_id=task_id)


def _global_emergency_stop() -> None:
    executor.emergency_stop("hotkey")
    agent_executor.stop(source="hotkey")
    command_manager.cancel_all("hotkey")
    automation_executor.cancel_all("hotkey")
    agent_execution_manager.cancel_all("hotkey")
    voice_interruption.interrupt(reason="hotkey")


hotkey = EmergencyHotkey(_global_emergency_stop)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ws_hub.set_loop(asyncio.get_running_loop())
    monitor.start()
    executor.on_finished = on_task_finished
    hotkey.start()
    task_scheduler.start()
    workflow_manager.start_watcher()
    proactive_monitor.start()
    resource_cleaner.start()
    system_api.hotkey_state.update(combo=hotkey.combo, error=hotkey.error)
    db.audit("app_started", version=VERSION, host=config.host, port=config.port)
    log.info("FLYNN %s ready on http://%s:%s", VERSION, config.host, config.port)
    yield
    resource_cleaner.stop()
    proactive_monitor.stop()
    task_scheduler.stop()
    workflow_manager.stop_watcher()
    automation_executor.cancel_all("shutdown")
    agent_execution_manager.cancel_all("shutdown")
    voice_interruption.interrupt(reason="shutdown")
    hotkey.stop()
    monitor.stop()
    if executor.busy():
        executor.emergency_stop("shutdown")
    if agent_executor.busy():
        agent_executor.stop(source="shutdown")
    command_manager.cancel_all("shutdown")
    browser_manager.close()
    db.audit("app_stopped")


app = FastAPI(title="FLYNN AI", version=VERSION, lifespan=lifespan, docs_url="/api/docs", redoc_url=None,
              openapi_url="/api/openapi.json")
app.middleware("http")(security_middleware)


@app.exception_handler(RequestValidationError)
async def validation_handler(_request: Request, exc: RequestValidationError):
    errors = [{"field": ".".join(str(p) for p in e.get("loc", [])[1:]), "message": e.get("msg")}
              for e in exc.errors()]
    return JSONResponse({"detail": "Invalid request", "errors": errors}, status_code=422)


@app.exception_handler(Exception)
async def unhandled_handler(_request: Request, exc: Exception):
    log.exception("Unhandled error")
    return JSONResponse({"detail": "Internal server error. See data/logs/flynn.log."}, status_code=500)


app.include_router(system_api.router)
app.include_router(chat_api.router)
app.include_router(actions_api.router)
app.include_router(memory_api.router)
app.include_router(vision_api.router)
app.include_router(agent_api.router)
app.include_router(browser_api.router)
app.include_router(research_api.router)
app.include_router(developer_api.router)
app.include_router(automation_api.router)
app.include_router(voice_api.router)
app.include_router(multimodal_api.router)
app.include_router(screen_api.router)
app.include_router(context_memory_api.router)
app.include_router(agents_api.router)
app.include_router(notifications_api.router)

# Serve the built dashboard (frontend/dist) when present.
DIST = config.frontend_dist
if (DIST / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        candidate = (DIST / path).resolve()
        if path and candidate.is_file() and DIST.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(DIST / "index.html")
else:
    @app.get("/", include_in_schema=False)
    async def no_frontend():
        return JSONResponse({"detail": "Frontend not built. Run 'npm run build' in frontend/ or use the Vite dev "
                                       "server at http://localhost:5173."})


def run() -> None:
    import uvicorn

    host = config.host
    if not config.allow_remote and host not in ("127.0.0.1", "localhost", "::1"):
        log.warning("FLYNN_HOST=%s is not loopback and FLYNN_ALLOW_REMOTE is false - binding 127.0.0.1", host)
        host = "127.0.0.1"
    uvicorn.run(app, host=host, port=config.port, log_level="info", access_log=False)


if __name__ == "__main__":
    run()
