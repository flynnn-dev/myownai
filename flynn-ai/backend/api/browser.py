"""Stage 3 Browser Automation, Tab Management, Page Intelligence & Download API."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from browser import download_manager, interaction, navigation, page_reader, screenshot, tab_manager
from browser.browser_manager import browser_manager
from config import config
from database import db
from memory.settings import settings_store

router = APIRouter(prefix="/api/browser", tags=["browser"])


class LaunchRequest(BaseModel):
    headless: bool | None = None
    persistent: bool = False


class NavigateRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    persistent: bool | None = None


class NewTabRequest(BaseModel):
    url: str | None = Field(default=None, max_length=2048)


class SwitchTabRequest(BaseModel):
    index: int = Field(ge=0)


class CloseTabRequest(BaseModel):
    index: int | None = Field(default=None, ge=0)


class InteractRequest(BaseModel):
    action: Literal["click", "fill", "select", "scroll", "back", "forward", "refresh", "screenshot", "submit"]
    selector: str | None = Field(default=None, max_length=300)
    value: str | None = Field(default=None, max_length=5000)
    direction: Literal["up", "down"] = "down"
    amount: int = Field(default=600, ge=50, le=5000)
    approved: bool = False


class DownloadRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    confirm_executable: bool = False


def _browser_opts():
    s = settings_store.get_settings()
    domains = s.get("browser_allowed_domains") or list(config.browser_allowed_domains)
    headless = bool(s.get("browser_headless", config.browser_headless))
    persistent = bool(s.get("browser_persistent_profile", False))
    return domains, headless, persistent


@router.get("/status")
async def browser_status():
    st = await run_in_threadpool(browser_manager.status)
    tabs = await run_in_threadpool(tab_manager.list_tabs)
    return {**st, **tabs}


@router.post("/launch")
async def browser_launch(req: LaunchRequest | None = None):
    body = req or LaunchRequest()
    _domains, def_headless, def_persistent = _browser_opts()
    headless = def_headless if body.headless is None else body.headless
    persistent = body.persistent if req is not None else def_persistent
    try:
        res = await run_in_threadpool(browser_manager.launch, headless=headless, persistent=persistent)
        db.audit("browser_launched", headless=headless, persistent=persistent, engine=res.get("engine"))
        return res
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/close")
async def browser_close():
    res = await run_in_threadpool(browser_manager.close)
    db.audit("browser_closed")
    return res


@router.post("/navigate")
async def browser_navigate(req: NavigateRequest):
    domains, headless, def_persistent = _browser_opts()
    persistent = def_persistent if req.persistent is None else req.persistent
    try:
        res = await run_in_threadpool(
            lambda: navigation.navigate(req.url, allowed_domains=domains, headless=headless, persistent=persistent)
        )
        db.audit("browser_navigate", url=res.get("url"))
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Navigation failed: {exc}") from exc


@router.get("/tabs")
async def browser_tabs():
    return await run_in_threadpool(tab_manager.list_tabs)


@router.post("/tabs/new")
async def browser_new_tab(req: NewTabRequest | None = None):
    body = req or NewTabRequest()
    domains, headless, persistent = _browser_opts()
    try:
        res = await run_in_threadpool(
            lambda: tab_manager.new_tab(body.url, allowed_domains=domains, headless=headless, persistent=persistent)
        )
        db.audit("browser_tab_opened", index=res.get("index"), url=res.get("url"))
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/tabs/switch")
async def browser_switch_tab(req: SwitchTabRequest):
    try:
        return await run_in_threadpool(tab_manager.switch_tab, req.index)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/tabs/close")
async def browser_close_tab(req: CloseTabRequest | None = None):
    body = req or CloseTabRequest()
    try:
        return await run_in_threadpool(tab_manager.close_tab, body.index)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/page")
async def browser_page(max_chars: int = Query(6000, ge=500, le=20000)):
    try:
        return await run_in_threadpool(lambda: page_reader.read_current_page(max_chars=max_chars))
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/screenshot")
async def browser_screenshot(full_page: bool = False):
    try:
        return await run_in_threadpool(lambda: screenshot.capture_browser_screenshot(full_page=full_page))
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/interact")
async def browser_interact(req: InteractRequest):
    try:
        if req.action == "click":
            res = await run_in_threadpool(
                lambda: interaction.click(req.selector or "", allow_high_risk=req.approved)
            )
        elif req.action == "fill":
            res = await run_in_threadpool(lambda: interaction.fill(req.selector or "", req.value or ""))
        elif req.action == "select":
            res = await run_in_threadpool(lambda: interaction.select_option(req.selector or "", req.value or ""))
        elif req.action == "scroll":
            res = await run_in_threadpool(lambda: interaction.scroll(req.direction, req.amount))
        elif req.action == "back":
            res = await run_in_threadpool(navigation.go_back)
        elif req.action == "forward":
            res = await run_in_threadpool(navigation.go_forward)
        elif req.action == "refresh":
            res = await run_in_threadpool(navigation.refresh)
        elif req.action == "screenshot":
            res = await run_in_threadpool(lambda: screenshot.capture_browser_screenshot(full_page=False))
        elif req.action == "submit":
            res = await run_in_threadpool(lambda: interaction.submit(req.selector, approved=req.approved))
        else:
            raise HTTPException(status_code=422, detail="Unsupported interaction action.")
        db.audit("browser_interact", action=req.action, selector=req.selector)
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/download")
async def browser_download(req: DownloadRequest):
    domains, _, _ = _browser_opts()
    try:
        return await run_in_threadpool(
            lambda: download_manager.download_file(
                req.url,
                confirm_executable=req.confirm_executable,
                allowed_domains=domains,
            )
        )
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Download failed: {exc}") from exc


@router.get("/downloads")
async def browser_downloads(limit: int = Query(30, ge=1, le=100)):
    return {"downloads": download_manager.list_downloads(limit=limit)}
