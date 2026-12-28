"""Stage 4 Autonomous Software Engineer & Developer Workspace API."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from developer import code_reviewer, debugger, documentation, project_analyzer, project_memory, test_runner
from developer.agent import developer_agent
from git import branch_manager, commit_manager, diff_manager, github_manager, repository_manager
from services import provider_manager
from terminal.command_manager import CommandApprovalRequired, command_manager
from workspace import change_tracker
from workspace.manager import workspace_manager

router = APIRouter(prefix="/api/developer", tags=["developer"])


# ------------------------------------------------------------------ Schemas
class RegisterProjectRequest(BaseModel):
    path: str = Field(min_length=1, max_length=1024)
    name: str | None = Field(default=None, max_length=100)
    description: str = Field(default="", max_length=1000)


class CreateProjectRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    stack: Literal["react-ts-tailwind", "python-fastapi", "node-express", "php-laravel", "blank"] = "react-ts-tailwind"
    description: str = Field(default="", max_length=1000)
    parent_dir: str | None = Field(default=None, max_length=1024)
    initialize_git: bool = True


class CreateFileRequest(BaseModel):
    path: str = Field(min_length=1, max_length=500)
    content: str = ""
    overwrite: bool = False


class UpdateFileRequest(BaseModel):
    path: str = Field(min_length=1, max_length=500)
    content: str | None = None
    target: str | None = None
    replacement: str | None = None


class RenamePathRequest(BaseModel):
    old_path: str = Field(min_length=1, max_length=500)
    new_path: str = Field(min_length=1, max_length=500)


class CreateFolderRequest(BaseModel):
    path: str = Field(min_length=1, max_length=500)


class AnalyzeRequest(BaseModel):
    project_id: int = Field(ge=1)


class CreateDevTaskRequest(BaseModel):
    objective: str = Field(min_length=3, max_length=3000)
    project_id: int | None = Field(default=None, ge=1)
    task_type: Literal["feature", "scaffold", "bugfix", "refactor", "test", "docs"] = "feature"
    conversation_id: int | None = Field(default=None, ge=1)


class ApproveDevTaskRequest(BaseModel):
    approve_commands: bool = False
    background: bool = True


class ExecuteCommandRequest(BaseModel):
    project_id: int = Field(ge=1)
    command: str | list[str]
    approved: bool = False
    timeout_s: float | None = Field(default=None, ge=1, le=600)
    background: bool = False


class RunTestsRequest(BaseModel):
    project_id: int = Field(ge=1)
    framework: str | None = Field(default=None, max_length=40)
    scope: Literal["unit", "integration", "build", "all"] = "all"


class CodeReviewRequest(BaseModel):
    project_id: int = Field(ge=1)
    files: list[str] | None = None
    use_ai: bool = True


class DebugAnalyzeRequest(BaseModel):
    project_id: int = Field(ge=1)
    error_text: str | None = Field(default=None, max_length=20000)
    objective: str = Field(default="Diagnose and propose a safe targeted fix.", max_length=1000)
    target_files: list[str] | None = None


class DebugApplyRequest(BaseModel):
    approved: bool = False
    patch_override: dict[str, str] | None = None
    run_verification: bool = True


class GitBranchRequest(BaseModel):
    project_id: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=80)
    checkout: bool = True
    approved: bool = True


class GitCheckpointRequest(BaseModel):
    project_id: int = Field(ge=1)
    label: str = Field(default="flynn-checkpoint", max_length=60)


class GitCommitRequest(BaseModel):
    project_id: int = Field(ge=1)
    message: str = Field(min_length=1, max_length=500)
    files: list[str] | None = None
    approved: bool = False


class GitPushRequest(BaseModel):
    project_id: int = Field(ge=1)
    remote: str = Field(default="origin", max_length=60)
    branch: str | None = Field(default=None, max_length=80)
    approved: bool = False


class ProjectPrefsRequest(BaseModel):
    preferences: dict[str, Any]


# ------------------------------------------------------------------ Helpers
def _handle_exc(exc: Exception) -> HTTPException:
    if isinstance(exc, CommandApprovalRequired):
        return HTTPException(
            status_code=409,
            detail={
                "message": str(exc),
                "risk_level": exc.risk_level,
                "command": exc.command_display,
                "approval_hash": exc.approval_hash,
            },
        )
    if isinstance(exc, PermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, KeyError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, FileNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, FileExistsError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=422, detail=str(exc))
    if isinstance(exc, RuntimeError):
        return HTTPException(status_code=409, detail=str(exc))
    return HTTPException(status_code=500, detail=str(exc))


# ------------------------------------------------------------------ Toolchain & Projects
@router.get("/toolchain")
async def get_toolchain(force: bool = False):
    return await run_in_threadpool(workspace_manager.detect_toolchain, force)


@router.get("/projects")
async def list_projects():
    return {"projects": workspace_manager.list_projects()}


@router.post("/projects/register")
async def register_project(req: RegisterProjectRequest):
    try:
        proj = await run_in_threadpool(
            lambda: workspace_manager.register_project(req.path, name=req.name, description=req.description)
        )
        return proj
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.post("/projects/create")
async def create_project(req: CreateProjectRequest):
    try:
        proj = await run_in_threadpool(
            lambda: workspace_manager.create_project(
                req.name,
                stack=req.stack,
                parent_dir=req.parent_dir,
                description=req.description,
                initialize_git=req.initialize_git,
            )
        )
        return proj
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.get("/projects/{project_id}")
async def get_project(project_id: int):
    try:
        proj = workspace_manager.get_project(project_id)
        arch = project_memory.get_architecture(project_id)
        changes = change_tracker.list_changes(project_id, limit=25)
        fws = await run_in_threadpool(test_runner.detected_frameworks, project_id)
        git_st = await run_in_threadpool(repository_manager.get_status, project_id)
        return {
            **proj,
            "architecture": arch,
            "recent_changes": changes,
            "test_frameworks": fws,
            "git": git_st,
        }
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.delete("/projects/{project_id}")
async def unregister_project(project_id: int):
    try:
        workspace_manager.unregister_project(project_id)
        return {"unregistered": True, "project_id": project_id}
    except Exception as exc:
        raise _handle_exc(exc) from exc


# ------------------------------------------------------------------ Files & Search
@router.get("/projects/{project_id}/files")
async def list_project_files(
    project_id: int,
    q: str | None = Query(default=None, max_length=200),
    max_depth: int = Query(default=5, ge=1, le=8),
):
    try:
        if q and q.strip():
            hits = await run_in_threadpool(workspace_manager.search_code, project_id, q.strip(), False)
            return {"project_id": project_id, "query": q.strip(), "matches": hits}
        tree = await run_in_threadpool(workspace_manager.tree, project_id, max_depth)
        changes = change_tracker.list_changes(project_id, limit=30)
        return {"project_id": project_id, "tree": tree, "recent_changes": changes}
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.get("/projects/{project_id}/file")
async def read_project_file(
    project_id: int,
    path: str = Query(..., min_length=1, max_length=500),
    start_line: int | None = Query(default=None, ge=1),
    end_line: int | None = Query(default=None, ge=1),
):
    try:
        return await run_in_threadpool(
            lambda: workspace_manager.read_file(project_id, path, start_line=start_line, end_line=end_line)
        )
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.post("/projects/{project_id}/file/create")
async def create_project_file(project_id: int, req: CreateFileRequest):
    try:
        return await run_in_threadpool(
            lambda: workspace_manager.create_file(project_id, req.path, req.content, overwrite=req.overwrite)
        )
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.put("/projects/{project_id}/file/update")
async def update_project_file(project_id: int, req: UpdateFileRequest):
    try:
        return await run_in_threadpool(
            lambda: workspace_manager.update_file(
                project_id,
                req.path,
                new_content=req.content,
                target=req.target,
                replacement=req.replacement,
            )
        )
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.post("/projects/{project_id}/file/rename")
async def rename_project_path(project_id: int, req: RenamePathRequest):
    try:
        return await run_in_threadpool(
            lambda: workspace_manager.rename_path(project_id, req.old_path, req.new_path)
        )
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.post("/projects/{project_id}/folder/create")
async def create_project_folder(project_id: int, req: CreateFolderRequest):
    try:
        return await run_in_threadpool(lambda: workspace_manager.create_folder(project_id, req.path))
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.post("/projects/{project_id}/docs/readme")
async def generate_project_readme(project_id: int, write: bool = False):
    try:
        return await run_in_threadpool(lambda: documentation.generate_readme(project_id, write=write))
    except Exception as exc:
        raise _handle_exc(exc) from exc


# ------------------------------------------------------------------ Analyze & Tasks
@router.post("/analyze")
async def analyze_project(req: AnalyzeRequest):
    try:
        return await project_analyzer.analyze_project(provider_manager, req.project_id)
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.post("/tasks")
async def create_dev_task(req: CreateDevTaskRequest):
    try:
        return await developer_agent.create_task(
            provider_manager,
            objective=req.objective.strip(),
            project_id=req.project_id,
            task_type=req.task_type,
            conversation_id=req.conversation_id,
        )
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.get("/tasks")
async def list_dev_tasks(project_id: int | None = Query(default=None, ge=1), limit: int = Query(25, ge=1, le=100)):
    return {"tasks": developer_agent.list_tasks(project_id=project_id, limit=limit)}


@router.get("/tasks/{task_id}")
async def get_dev_task(task_id: int):
    t = developer_agent.get_task(task_id)
    if not t:
        raise HTTPException(status_code=404, detail=f"Development task #{task_id} not found.")
    return t


@router.post("/tasks/{task_id}/approve")
async def approve_dev_task(task_id: int, req: ApproveDevTaskRequest | None = None):
    body = req or ApproveDevTaskRequest()
    try:
        return await developer_agent.approve_and_execute(
            provider_manager,
            task_id,
            approve_commands=body.approve_commands,
            background=body.background,
        )
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.post("/tasks/{task_id}/cancel")
async def cancel_dev_task(task_id: int):
    try:
        return developer_agent.cancel_task(task_id)
    except Exception as exc:
        raise _handle_exc(exc) from exc


# ------------------------------------------------------------------ Terminal Commands
@router.post("/commands/execute")
async def execute_command(req: ExecuteCommandRequest):
    try:
        return await run_in_threadpool(
            lambda: command_manager.execute(
                req.project_id,
                req.command,
                approved=req.approved,
                timeout_s=req.timeout_s,
                background=req.background,
            )
        )
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.post("/commands/{command_id}/cancel")
async def cancel_command(command_id: str):
    try:
        return await run_in_threadpool(command_manager.cancel, command_id)
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.get("/commands/history")
async def command_history(project_id: int | None = Query(default=None, ge=1), limit: int = Query(40, ge=1, le=200)):
    return {"commands": command_manager.history(project_id=project_id, limit=limit), "running": command_manager.running_count()}


# ------------------------------------------------------------------ Testing & Code Review
@router.post("/tests/run")
async def run_tests(req: RunTestsRequest):
    try:
        return await run_in_threadpool(
            lambda: test_runner.run_project_tests(req.project_id, framework=req.framework, scope=req.scope)
        )
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.get("/tests/history")
async def test_history(project_id: int | None = Query(default=None, ge=1), limit: int = Query(30, ge=1, le=100)):
    return {"results": test_runner.history(project_id=project_id, limit=limit)}


@router.post("/review")
async def review_code(req: CodeReviewRequest):
    try:
        return await code_reviewer.review_project(
            provider_manager, req.project_id, rel_paths=req.files, use_ai=req.use_ai
        )
    except Exception as exc:
        raise _handle_exc(exc) from exc


# ------------------------------------------------------------------ Debugging
@router.post("/debug/analyze")
async def debug_analyze(req: DebugAnalyzeRequest):
    try:
        return await debugger.diagnose_error(
            provider_manager,
            req.project_id,
            error_text=req.error_text,
            objective=req.objective,
            target_files=req.target_files,
        )
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.post("/debug/{debug_id}/apply")
async def debug_apply(debug_id: int, req: DebugApplyRequest):
    try:
        return await run_in_threadpool(
            lambda: debugger.apply_fix(
                debug_id,
                approved=req.approved,
                patch_override=req.patch_override,
                run_verification=req.run_verification,
            )
        )
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.get("/debug/history")
async def debug_history(project_id: int | None = Query(default=None, ge=1), limit: int = Query(30, ge=1, le=100)):
    return {"sessions": debugger.history(project_id=project_id, limit=limit)}


# ------------------------------------------------------------------ Git & GitHub
@router.get("/git/status")
async def git_status(project_id: int = Query(..., ge=1)):
    try:
        st = await run_in_threadpool(repository_manager.get_status, project_id)
        branches = await run_in_threadpool(branch_manager.list_branches, project_id)
        remotes = await run_in_threadpool(github_manager.inspect_remote, project_id)
        return {**st, "branches": branches.get("branches", []), "remote_info": remotes.get("remotes", {})}
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.get("/git/diff")
async def git_diff(
    project_id: int = Query(..., ge=1),
    staged: bool = False,
    path: str | None = Query(default=None, max_length=500),
):
    try:
        return await run_in_threadpool(lambda: diff_manager.get_diff(project_id, staged=staged, rel_path=path))
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.post("/git/branch")
async def git_branch(req: GitBranchRequest):
    try:
        return await run_in_threadpool(
            lambda: branch_manager.create_branch(req.project_id, req.name, checkout=req.checkout, approved=req.approved)
        )
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.post("/git/checkpoint")
async def git_checkpoint(req: GitCheckpointRequest):
    try:
        return await run_in_threadpool(lambda: branch_manager.create_checkpoint(req.project_id, label=req.label))
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.post("/git/commit")
async def git_commit(req: GitCommitRequest):
    try:
        return await run_in_threadpool(
            lambda: commit_manager.commit(req.project_id, req.message, files=req.files, approved=req.approved)
        )
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.post("/git/push")
async def git_push(req: GitPushRequest):
    try:
        return await run_in_threadpool(
            lambda: github_manager.push(req.project_id, remote=req.remote, branch=req.branch, approved=req.approved)
        )
    except Exception as exc:
        raise _handle_exc(exc) from exc


# ------------------------------------------------------------------ Project Memory
@router.get("/memory/{project_id}")
async def get_dev_memory(project_id: int):
    try:
        workspace_manager.get_project(project_id)
        return project_memory.get_project_memory(project_id)
    except Exception as exc:
        raise _handle_exc(exc) from exc


@router.put("/memory/{project_id}/preferences")
async def set_dev_preferences(project_id: int, req: ProjectPrefsRequest):
    try:
        workspace_manager.get_project(project_id)
        return {"project_id": project_id, "preferences": project_memory.set_preferences(project_id, req.preferences)}
    except Exception as exc:
        raise _handle_exc(exc) from exc
