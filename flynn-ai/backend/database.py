"""SQLite persistence layer for FLYNN (Stages 1-6).

Tables:
  conversations, messages, settings, preferences, user_preferences,
  tasks, actions, task_steps, observations, execution_logs, audit_log,
  research_tasks, research_sources, research_reports, browser_downloads, search_cache,
  projects, project_files_index, project_architecture, development_tasks,
  code_changes, test_results, debugging_history, command_history,
  git_history, development_preferences,
  automation_tasks, workflows, workflow_steps, scheduled_tasks,
  automation_executions, automation_logs, approval_requests, workspaces, personal_memory,
  conversation_sessions, conversation_summaries, voice_sessions, voice_settings,
  multimodal_assets, context_snapshots, memory_entries, agents, agent_executions,
  agent_delegations, task_evaluations, notifications, notification_preferences,
  gemini_usage_logs
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from config import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL DEFAULT 'New conversation',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role            TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content         TEXT NOT NULL,
    provider        TEXT,
    model           TEXT,
    task_id         INTEGER,
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, id);

CREATE TABLE IF NOT EXISTS settings (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS preferences (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_preferences (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER REFERENCES conversations(id) ON DELETE SET NULL,
    instruction     TEXT NOT NULL,
    summary         TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL,
    requires_confirmation INTEGER NOT NULL DEFAULT 0,
    error           TEXT,
    provider        TEXT,
    mode            TEXT NOT NULL DEFAULT 'action',
    goal            TEXT NOT NULL DEFAULT '',
    current_step_index INTEGER NOT NULL DEFAULT 0,
    total_steps     INTEGER NOT NULL DEFAULT 0,
    current_app     TEXT,
    approval_level  INTEGER NOT NULL DEFAULT 1,
    paused          INTEGER NOT NULL DEFAULT 0,
    result_summary  TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tasks_created ON tasks(id DESC);

CREATE TABLE IF NOT EXISTS actions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    position        INTEGER NOT NULL,
    type            TEXT NOT NULL,
    params          TEXT NOT NULL,
    description     TEXT NOT NULL,
    valid           INTEGER NOT NULL,
    validation_error TEXT,
    risk            TEXT NOT NULL DEFAULT 'normal',
    status          TEXT NOT NULL,
    result          TEXT,
    error           TEXT,
    started_at      TEXT,
    finished_at     TEXT
);
CREATE INDEX IF NOT EXISTS idx_actions_task ON actions(task_id, position);

CREATE TABLE IF NOT EXISTS task_steps (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    step_index      INTEGER NOT NULL,
    action_type     TEXT NOT NULL,
    params          TEXT NOT NULL,
    params_hash     TEXT NOT NULL,
    description     TEXT NOT NULL,
    expected_result TEXT NOT NULL DEFAULT '',
    validation_condition TEXT NOT NULL DEFAULT '',
    risk_level      INTEGER NOT NULL DEFAULT 1,
    risk_reason     TEXT,
    consequence     TEXT NOT NULL DEFAULT '',
    valid           INTEGER NOT NULL DEFAULT 1,
    validation_error TEXT,
    approved        INTEGER NOT NULL DEFAULT 0,
    approved_hash   TEXT,
    status          TEXT NOT NULL DEFAULT 'PENDING',
    retry_count     INTEGER NOT NULL DEFAULT 0,
    max_retries     INTEGER NOT NULL DEFAULT 2,
    result          TEXT,
    error           TEXT,
    recovery_note   TEXT,
    started_at      TEXT,
    finished_at     TEXT
);
CREATE INDEX IF NOT EXISTS idx_task_steps_task ON task_steps(task_id, step_index);

CREATE TABLE IF NOT EXISTS observations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         INTEGER REFERENCES tasks(id) ON DELETE CASCADE,
    step_id         INTEGER REFERENCES task_steps(id) ON DELETE CASCADE,
    source          TEXT NOT NULL,
    active_app      TEXT,
    window_title    TEXT,
    screen_width    INTEGER,
    screen_height   INTEGER,
    image_width     INTEGER,
    image_height    INTEGER,
    elements_json   TEXT NOT NULL DEFAULT '[]',
    summary         TEXT NOT NULL DEFAULT '',
    image_b64       TEXT,
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_observations_task ON observations(task_id, id DESC);

CREATE TABLE IF NOT EXISTS execution_logs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    step_id         INTEGER REFERENCES task_steps(id) ON DELETE SET NULL,
    level           TEXT NOT NULL DEFAULT 'info',
    phase           TEXT NOT NULL DEFAULT 'SYSTEM',
    message         TEXT NOT NULL,
    details         TEXT,
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_execution_logs_task ON execution_logs(task_id, id);

CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT NOT NULL,
    event       TEXT NOT NULL,
    details     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS research_tasks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER REFERENCES conversations(id) ON DELETE SET NULL,
    objective       TEXT NOT NULL,
    mode            TEXT NOT NULL DEFAULT 'research',
    status          TEXT NOT NULL DEFAULT 'PENDING',
    search_provider TEXT,
    queries_json    TEXT NOT NULL DEFAULT '[]',
    summary         TEXT NOT NULL DEFAULT '',
    analysis_json   TEXT NOT NULL DEFAULT '{}',
    comparison_json TEXT NOT NULL DEFAULT '{}',
    limitations     TEXT NOT NULL DEFAULT '',
    report_markdown TEXT NOT NULL DEFAULT '',
    report_html     TEXT NOT NULL DEFAULT '',
    error           TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_research_tasks_created ON research_tasks(id DESC);

CREATE TABLE IF NOT EXISTS research_sources (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    research_task_id INTEGER NOT NULL REFERENCES research_tasks(id) ON DELETE CASCADE,
    url             TEXT NOT NULL,
    normalized_url  TEXT NOT NULL,
    title           TEXT NOT NULL DEFAULT '',
    domain          TEXT NOT NULL DEFAULT '',
    source_type     TEXT NOT NULL DEFAULT 'unknown',
    reliability_note TEXT NOT NULL DEFAULT '',
    author          TEXT,
    published_at    TEXT,
    snippet         TEXT NOT NULL DEFAULT '',
    content_excerpt TEXT NOT NULL DEFAULT '',
    headings_json   TEXT NOT NULL DEFAULT '[]',
    tables_json     TEXT NOT NULL DEFAULT '[]',
    links_json      TEXT NOT NULL DEFAULT '[]',
    accessed_at     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_research_sources_task ON research_sources(research_task_id, id);

CREATE TABLE IF NOT EXISTS research_reports (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    research_task_id INTEGER REFERENCES research_tasks(id) ON DELETE CASCADE,
    title           TEXT NOT NULL,
    objective       TEXT NOT NULL,
    format          TEXT NOT NULL,
    file_path       TEXT,
    content         TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_research_reports_created ON research_reports(id DESC);

CREATE TABLE IF NOT EXISTS browser_downloads (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
    url             TEXT NOT NULL,
    filename        TEXT NOT NULL,
    file_path       TEXT NOT NULL,
    content_type    TEXT NOT NULL DEFAULT '',
    size_bytes      INTEGER NOT NULL DEFAULT 0,
    status          TEXT NOT NULL,
    requires_confirmation INTEGER NOT NULL DEFAULT 0,
    approved        INTEGER NOT NULL DEFAULT 0,
    error           TEXT,
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_browser_downloads_created ON browser_downloads(id DESC);

CREATE TABLE IF NOT EXISTS search_cache (
    cache_key       TEXT PRIMARY KEY,
    provider        TEXT NOT NULL,
    results_json    TEXT NOT NULL,
    created_at      REAL NOT NULL
);

-- Stage 4: Autonomous Software Engineer & Developer Workspace
CREATE TABLE IF NOT EXISTS projects (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    path            TEXT NOT NULL UNIQUE,
    language        TEXT NOT NULL DEFAULT 'unknown',
    framework       TEXT NOT NULL DEFAULT 'unknown',
    description     TEXT NOT NULL DEFAULT '',
    git_branch      TEXT,
    git_remote      TEXT,
    status          TEXT NOT NULL DEFAULT 'active',
    last_activity   TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_projects_activity ON projects(last_activity DESC);

CREATE TABLE IF NOT EXISTS project_files_index (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    rel_path        TEXT NOT NULL,
    language        TEXT NOT NULL DEFAULT 'text',
    size_bytes      INTEGER NOT NULL DEFAULT 0,
    sha256          TEXT NOT NULL DEFAULT '',
    is_entry_point  INTEGER NOT NULL DEFAULT 0,
    summary         TEXT NOT NULL DEFAULT '',
    updated_at      TEXT NOT NULL,
    UNIQUE(project_id, rel_path)
);
CREATE INDEX IF NOT EXISTS idx_pfi_project ON project_files_index(project_id);

CREATE TABLE IF NOT EXISTS project_architecture (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL UNIQUE REFERENCES projects(id) ON DELETE CASCADE,
    summary         TEXT NOT NULL DEFAULT '',
    languages_json  TEXT NOT NULL DEFAULT '[]',
    frameworks_json TEXT NOT NULL DEFAULT '[]',
    dependencies_json TEXT NOT NULL DEFAULT '{}',
    entry_points_json TEXT NOT NULL DEFAULT '[]',
    config_files_json TEXT NOT NULL DEFAULT '[]',
    folder_structure_json TEXT NOT NULL DEFAULT '[]',
    conventions_json TEXT NOT NULL DEFAULT '[]',
    decisions_json  TEXT NOT NULL DEFAULT '[]',
    known_bugs_json TEXT NOT NULL DEFAULT '[]',
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS development_tasks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER REFERENCES projects(id) ON DELETE CASCADE,
    conversation_id INTEGER REFERENCES conversations(id) ON DELETE SET NULL,
    objective       TEXT NOT NULL,
    task_type       TEXT NOT NULL DEFAULT 'feature',
    status          TEXT NOT NULL DEFAULT 'PENDING',
    plan_json       TEXT NOT NULL DEFAULT '{}',
    proposed_changes_json TEXT NOT NULL DEFAULT '[]',
    steps_json      TEXT NOT NULL DEFAULT '[]',
    questions_json  TEXT NOT NULL DEFAULT '[]',
    report_json     TEXT NOT NULL DEFAULT '{}',
    requires_approval INTEGER NOT NULL DEFAULT 1,
    approved        INTEGER NOT NULL DEFAULT 0,
    approved_hash   TEXT,
    error           TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dev_tasks_created ON development_tasks(id DESC);

CREATE TABLE IF NOT EXISTS code_changes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    task_id         INTEGER REFERENCES development_tasks(id) ON DELETE SET NULL,
    rel_path        TEXT NOT NULL,
    change_type     TEXT NOT NULL,
    old_hash        TEXT,
    new_hash        TEXT,
    diff_text       TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'proposed',
    approved        INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL,
    applied_at      TEXT
);
CREATE INDEX IF NOT EXISTS idx_code_changes_project ON code_changes(project_id, id DESC);

CREATE TABLE IF NOT EXISTS test_results (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    task_id         INTEGER REFERENCES development_tasks(id) ON DELETE SET NULL,
    framework       TEXT NOT NULL,
    command         TEXT NOT NULL,
    status          TEXT NOT NULL,
    passed_count    INTEGER NOT NULL DEFAULT 0,
    failed_count    INTEGER NOT NULL DEFAULT 0,
    skipped_count   INTEGER NOT NULL DEFAULT 0,
    duration_ms     INTEGER NOT NULL DEFAULT 0,
    output          TEXT NOT NULL DEFAULT '',
    summary         TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_test_results_project ON test_results(project_id, id DESC);

CREATE TABLE IF NOT EXISTS debugging_history (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    task_id         INTEGER REFERENCES development_tasks(id) ON DELETE SET NULL,
    error_summary   TEXT NOT NULL,
    exception_type  TEXT NOT NULL DEFAULT 'UnknownError',
    root_cause      TEXT NOT NULL DEFAULT '',
    affected_files_json TEXT NOT NULL DEFAULT '[]',
    proposed_fix_json TEXT NOT NULL DEFAULT '{}',
    attempt_count   INTEGER NOT NULL DEFAULT 0,
    status          TEXT NOT NULL DEFAULT 'analyzed',
    verification_result TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_debug_history_project ON debugging_history(project_id, id DESC);

CREATE TABLE IF NOT EXISTS command_history (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    task_id         INTEGER REFERENCES development_tasks(id) ON DELETE SET NULL,
    command_id      TEXT NOT NULL UNIQUE,
    argv_json       TEXT NOT NULL,
    command_display TEXT NOT NULL,
    cwd             TEXT NOT NULL,
    risk_level      INTEGER NOT NULL DEFAULT 1,
    approved        INTEGER NOT NULL DEFAULT 0,
    status          TEXT NOT NULL,
    exit_code       INTEGER,
    stdout          TEXT NOT NULL DEFAULT '',
    stderr          TEXT NOT NULL DEFAULT '',
    duration_ms     INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL,
    finished_at     TEXT
);
CREATE INDEX IF NOT EXISTS idx_command_history_project ON command_history(project_id, id DESC);

CREATE TABLE IF NOT EXISTS git_history (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    action          TEXT NOT NULL,
    branch          TEXT,
    commit_hash     TEXT,
    message         TEXT NOT NULL DEFAULT '',
    files_json      TEXT NOT NULL DEFAULT '[]',
    approved        INTEGER NOT NULL DEFAULT 0,
    result          TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_git_history_project ON git_history(project_id, id DESC);

CREATE TABLE IF NOT EXISTS development_preferences (
    project_id      INTEGER NOT NULL DEFAULT 0,
    key             TEXT NOT NULL,
    value           TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    PRIMARY KEY (project_id, key)
);

-- Stage 5: Advanced Automation & Personal Productivity Agent
CREATE TABLE IF NOT EXISTS automation_tasks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_uid        TEXT NOT NULL UNIQUE,
    conversation_id INTEGER REFERENCES conversations(id) ON DELETE SET NULL,
    instruction     TEXT NOT NULL,
    summary         TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'PENDING',
    risk_level      TEXT NOT NULL DEFAULT 'LOW',
    plan_json       TEXT NOT NULL DEFAULT '{}',
    steps_json      TEXT NOT NULL DEFAULT '[]',
    current_step_index INTEGER NOT NULL DEFAULT 0,
    total_steps     INTEGER NOT NULL DEFAULT 0,
    progress_percent INTEGER NOT NULL DEFAULT 0,
    explanation     TEXT NOT NULL DEFAULT '',
    result_summary  TEXT,
    error           TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_auto_tasks_created ON automation_tasks(id DESC);

CREATE TABLE IF NOT EXISTS workflows (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    trigger_type    TEXT NOT NULL DEFAULT 'manual',
    trigger_config_json TEXT NOT NULL DEFAULT '{}',
    conditions_json TEXT NOT NULL DEFAULT '[]',
    required_permissions_json TEXT NOT NULL DEFAULT '[]',
    enabled         INTEGER NOT NULL DEFAULT 1,
    last_run_at     TEXT,
    run_count       INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_workflows_enabled ON workflows(enabled, id DESC);

CREATE TABLE IF NOT EXISTS workflow_steps (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    workflow_id     INTEGER NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    step_order      INTEGER NOT NULL,
    action_type     TEXT NOT NULL,
    params_json     TEXT NOT NULL DEFAULT '{}',
    description     TEXT NOT NULL DEFAULT '',
    risk_level      TEXT NOT NULL DEFAULT 'LOW',
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wf_steps_wf ON workflow_steps(workflow_id, step_order);

CREATE TABLE IF NOT EXISTS scheduled_tasks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    schedule_type   TEXT NOT NULL DEFAULT 'daily',
    schedule_config_json TEXT NOT NULL DEFAULT '{}',
    timezone        TEXT NOT NULL DEFAULT 'UTC',
    target_type     TEXT NOT NULL DEFAULT 'automation',
    target_id       INTEGER,
    instruction     TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'active',
    requires_approval INTEGER NOT NULL DEFAULT 1,
    next_run_at     TEXT,
    last_run_at     TEXT,
    last_run_key    TEXT,
    run_count       INTEGER NOT NULL DEFAULT 0,
    last_result     TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sched_status_next ON scheduled_tasks(status, next_run_at);

CREATE TABLE IF NOT EXISTS automation_executions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         INTEGER REFERENCES automation_tasks(id) ON DELETE SET NULL,
    workflow_id     INTEGER REFERENCES workflows(id) ON DELETE SET NULL,
    scheduled_task_id INTEGER REFERENCES scheduled_tasks(id) ON DELETE SET NULL,
    trigger_source  TEXT NOT NULL DEFAULT 'manual',
    status          TEXT NOT NULL DEFAULT 'RUNNING',
    started_at      TEXT NOT NULL,
    finished_at     TEXT,
    duration_ms     INTEGER NOT NULL DEFAULT 0,
    summary         TEXT NOT NULL DEFAULT '',
    undo_manifest_json TEXT NOT NULL DEFAULT '[]',
    error           TEXT
);
CREATE INDEX IF NOT EXISTS idx_auto_exec_created ON automation_executions(id DESC);

CREATE TABLE IF NOT EXISTS automation_logs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         INTEGER REFERENCES automation_tasks(id) ON DELETE CASCADE,
    execution_id    INTEGER REFERENCES automation_executions(id) ON DELETE SET NULL,
    step_index      INTEGER,
    action          TEXT NOT NULL,
    level           TEXT NOT NULL DEFAULT 'info',
    status          TEXT NOT NULL DEFAULT 'ok',
    approval_status TEXT NOT NULL DEFAULT 'not_required',
    message         TEXT NOT NULL,
    details_json    TEXT,
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_auto_logs_created ON automation_logs(id DESC);

CREATE TABLE IF NOT EXISTS approval_requests (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    request_uid     TEXT NOT NULL UNIQUE,
    task_id         INTEGER NOT NULL REFERENCES automation_tasks(id) ON DELETE CASCADE,
    execution_id    INTEGER REFERENCES automation_executions(id) ON DELETE SET NULL,
    action_type     TEXT NOT NULL,
    params_json     TEXT NOT NULL,
    params_hash     TEXT NOT NULL,
    risk_level      TEXT NOT NULL,
    consequence     TEXT NOT NULL DEFAULT '',
    preview_json    TEXT NOT NULL DEFAULT '{}',
    status          TEXT NOT NULL DEFAULT 'PENDING',
    decided_at      TEXT,
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_approvals_task ON approval_requests(task_id, id);

CREATE TABLE IF NOT EXISTS workspaces (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    path            TEXT NOT NULL UNIQUE,
    kind            TEXT NOT NULL DEFAULT 'automation',
    read_only       INTEGER NOT NULL DEFAULT 0,
    approved        INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS personal_memory (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    category        TEXT NOT NULL,
    key             TEXT NOT NULL DEFAULT '',
    title           TEXT NOT NULL,
    content         TEXT NOT NULL,
    metadata_json   TEXT NOT NULL DEFAULT '{}',
    source          TEXT NOT NULL DEFAULT 'user',
    approved        INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pmem_cat ON personal_memory(category, id DESC);

-- Stage 6 Ultimate: Multimodal, Voice, Context, Long-Term Memory, Multi-Agent, Eval & Proactive
CREATE TABLE IF NOT EXISTS conversation_sessions (
    conversation_id   INTEGER PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
    active_project_id INTEGER,
    personality_mode  TEXT NOT NULL DEFAULT 'normal',
    interaction_mode  TEXT NOT NULL DEFAULT 'combined',
    context_summary   TEXT NOT NULL DEFAULT '',
    metadata_json     TEXT NOT NULL DEFAULT '{}',
    updated_at        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversation_summaries (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    summary         TEXT NOT NULL,
    message_count   INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_conv_sum_conv ON conversation_summaries(conversation_id, id DESC);

CREATE TABLE IF NOT EXISTS voice_sessions (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    session_uid            TEXT NOT NULL UNIQUE,
    mode                   TEXT NOT NULL DEFAULT 'push_to_talk',
    transport_mode         TEXT NOT NULL DEFAULT 'turn_based_streaming',
    status                 TEXT NOT NULL DEFAULT 'active',
    mic_permission_granted INTEGER NOT NULL DEFAULT 0,
    input_device           TEXT NOT NULL DEFAULT '',
    output_device          TEXT NOT NULL DEFAULT '',
    wake_word_enabled      INTEGER NOT NULL DEFAULT 0,
    started_at             TEXT NOT NULL,
    stopped_at             TEXT,
    metadata_json          TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_voice_sess_started ON voice_sessions(id DESC);

CREATE TABLE IF NOT EXISTS voice_settings (
    key         TEXT PRIMARY KEY,
    value_json  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS multimodal_assets (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_uid          TEXT NOT NULL UNIQUE,
    kind               TEXT NOT NULL,
    filename           TEXT NOT NULL,
    mime_type          TEXT NOT NULL,
    size_bytes         INTEGER NOT NULL DEFAULT 0,
    disk_path          TEXT NOT NULL,
    sha256             TEXT NOT NULL DEFAULT '',
    disclosed_to_cloud INTEGER NOT NULL DEFAULT 0,
    disclosure_note    TEXT NOT NULL DEFAULT '',
    metadata_json      TEXT NOT NULL DEFAULT '{}',
    analysis_json      TEXT,
    expires_at         TEXT NOT NULL,
    created_at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mm_assets_created ON multimodal_assets(id DESC);

CREATE TABLE IF NOT EXISTS context_snapshots (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id   INTEGER,
    active_project_id INTEGER,
    active_app        TEXT,
    browser_url       TEXT,
    active_task_id    INTEGER,
    summary           TEXT NOT NULL DEFAULT '',
    payload_json      TEXT NOT NULL DEFAULT '{}',
    expires_at        TEXT NOT NULL,
    created_at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ctx_snap_created ON context_snapshots(id DESC);

CREATE TABLE IF NOT EXISTS memory_entries (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_uid         TEXT NOT NULL UNIQUE,
    category          TEXT NOT NULL,
    title             TEXT NOT NULL,
    content           TEXT NOT NULL,
    tags_json         TEXT NOT NULL DEFAULT '[]',
    embedding_json    TEXT,
    importance        REAL NOT NULL DEFAULT 0.5,
    source            TEXT NOT NULL DEFAULT 'user',
    approved          INTEGER NOT NULL DEFAULT 1,
    requires_approval INTEGER NOT NULL DEFAULT 0,
    conflict_of_id    INTEGER,
    expires_at        TEXT,
    access_count      INTEGER NOT NULL DEFAULT 0,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mem_entries_cat ON memory_entries(category, updated_at DESC);

CREATE TABLE IF NOT EXISTS agents (
    agent_id           TEXT PRIMARY KEY,
    name               TEXT NOT NULL,
    role               TEXT NOT NULL,
    description        TEXT NOT NULL DEFAULT '',
    scope              TEXT NOT NULL DEFAULT '',
    allowed_tools_json TEXT NOT NULL DEFAULT '[]',
    enabled            INTEGER NOT NULL DEFAULT 1,
    max_depth          INTEGER NOT NULL DEFAULT 3,
    max_tool_calls     INTEGER NOT NULL DEFAULT 12,
    timeout_s          REAL NOT NULL DEFAULT 120.0,
    updated_at         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_executions (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    exec_uid          TEXT NOT NULL UNIQUE,
    parent_exec_id    INTEGER,
    agent_id          TEXT NOT NULL,
    conversation_id   INTEGER,
    goal              TEXT NOT NULL,
    status            TEXT NOT NULL DEFAULT 'PENDING',
    depth             INTEGER NOT NULL DEFAULT 0,
    tool_calls_used   INTEGER NOT NULL DEFAULT 0,
    plan_json         TEXT NOT NULL DEFAULT '{}',
    steps_json        TEXT NOT NULL DEFAULT '[]',
    result_summary    TEXT NOT NULL DEFAULT '',
    evidence_json     TEXT NOT NULL DEFAULT '[]',
    evaluation_id     INTEGER,
    requires_approval INTEGER NOT NULL DEFAULT 0,
    approved          INTEGER NOT NULL DEFAULT 0,
    approved_hash     TEXT,
    error             TEXT,
    started_at        TEXT NOT NULL,
    finished_at       TEXT
);
CREATE INDEX IF NOT EXISTS idx_agent_exec_started ON agent_executions(id DESC);

CREATE TABLE IF NOT EXISTS agent_delegations (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_exec_id INTEGER NOT NULL,
    child_exec_id  INTEGER,
    from_agent     TEXT NOT NULL,
    to_agent       TEXT NOT NULL,
    reason         TEXT NOT NULL DEFAULT '',
    status         TEXT NOT NULL DEFAULT 'PENDING',
    created_at     TEXT NOT NULL,
    finished_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_agent_deleg_parent ON agent_delegations(parent_exec_id, id DESC);

CREATE TABLE IF NOT EXISTS task_evaluations (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    execution_id       INTEGER,
    task_ref           TEXT NOT NULL DEFAULT '',
    completed          INTEGER NOT NULL DEFAULT 0,
    tool_succeeded     INTEGER NOT NULL DEFAULT 0,
    has_evidence       INTEGER NOT NULL DEFAULT 0,
    failure_class      TEXT NOT NULL DEFAULT 'none',
    retry_safe         INTEGER NOT NULL DEFAULT 0,
    needs_user_input   INTEGER NOT NULL DEFAULT 0,
    confidence         REAL NOT NULL DEFAULT 0.0,
    uncertainty_note   TEXT NOT NULL DEFAULT '',
    evidence_json      TEXT NOT NULL DEFAULT '[]',
    recovery_plan_json TEXT NOT NULL DEFAULT '{}',
    created_at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_task_eval_exec ON task_evaluations(id DESC);

CREATE TABLE IF NOT EXISTS notifications (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    notif_uid        TEXT NOT NULL UNIQUE,
    source           TEXT NOT NULL,
    category         TEXT NOT NULL,
    priority         TEXT NOT NULL DEFAULT 'normal',
    title            TEXT NOT NULL,
    message          TEXT NOT NULL,
    payload_json     TEXT NOT NULL DEFAULT '{}',
    read             INTEGER NOT NULL DEFAULT 0,
    dismissed        INTEGER NOT NULL DEFAULT 0,
    suppressed_quiet INTEGER NOT NULL DEFAULT 0,
    created_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notif_created ON notifications(id DESC);

CREATE TABLE IF NOT EXISTS notification_preferences (
    key         TEXT PRIMARY KEY,
    value_json  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gemini_usage_logs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    model         TEXT NOT NULL,
    operation     TEXT NOT NULL,
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens  INTEGER NOT NULL DEFAULT 0,
    latency_ms    INTEGER NOT NULL DEFAULT 0,
    ok            INTEGER NOT NULL DEFAULT 1,
    error         TEXT,
    created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_gemini_usage_created ON gemini_usage_logs(id DESC);
"""

_TASK_MIGRATIONS = {
    "mode": "TEXT NOT NULL DEFAULT 'action'",
    "goal": "TEXT NOT NULL DEFAULT ''",
    "current_step_index": "INTEGER NOT NULL DEFAULT 0",
    "total_steps": "INTEGER NOT NULL DEFAULT 0",
    "current_app": "TEXT",
    "approval_level": "INTEGER NOT NULL DEFAULT 1",
    "paused": "INTEGER NOT NULL DEFAULT 0",
    "result_summary": "TEXT",
}


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._conn.executescript(SCHEMA)
            self._migrate()
            # Tasks left running when the app was closed can never finish.
            now = utcnow()
            self._conn.execute(
                "UPDATE tasks SET status='failed', error='Interrupted by application restart', updated_at=? "
                "WHERE status IN ('running', 'approved')",
                (now,),
            )
            self._conn.execute(
                "UPDATE tasks SET status='FAILED', error='Interrupted by application restart', paused=0, updated_at=? "
                "WHERE status IN ('PLANNING', 'EXECUTING', 'VERIFYING')",
                (now,),
            )
            self._conn.execute(
                "UPDATE actions SET status='cancelled', error='Interrupted by application restart' "
                "WHERE status IN ('running', 'pending') AND task_id IN (SELECT id FROM tasks WHERE status='failed')"
            )
            self._conn.execute(
                "UPDATE task_steps SET status='CANCELLED', error='Interrupted by application restart' "
                "WHERE status IN ('EXECUTING', 'VERIFYING', 'PENDING') "
                "AND task_id IN (SELECT id FROM tasks WHERE status='FAILED')"
            )
            self._conn.execute(
                "UPDATE research_tasks SET status='FAILED', error='Interrupted by application restart', updated_at=? "
                "WHERE status IN ('PLANNING', 'SEARCHING', 'COLLECTING', 'ANALYZING')",
                (now,),
            )
            self._conn.execute(
                "UPDATE development_tasks SET status='FAILED', error='Interrupted by application restart', updated_at=? "
                "WHERE status IN ('PLANNING', 'EXECUTING', 'VERIFYING')",
                (now,),
            )
            self._conn.execute(
                "UPDATE command_history SET status='cancelled', finished_at=? WHERE status='running'",
                (now,),
            )
            self._conn.execute(
                "UPDATE automation_tasks SET status='FAILED', error='Interrupted by application restart', updated_at=? "
                "WHERE status IN ('PLANNING', 'RUNNING')",
                (now,),
            )
            self._conn.execute(
                "UPDATE automation_executions SET status='FAILED', error='Interrupted by application restart', finished_at=? "
                "WHERE status='RUNNING'",
                (now,),
            )
            self._conn.execute(
                "UPDATE agent_executions SET status='FAILED', error='Interrupted by application restart', finished_at=? "
                "WHERE status IN ('RUNNING', 'PLANNING', 'VERIFYING')",
                (now,),
            )
            self._conn.execute(
                "UPDATE voice_sessions SET status='stopped', stopped_at=? WHERE status='active'",
                (now,),
            )

    def _migrate(self) -> None:
        cols = {row["name"] for row in self._conn.execute("PRAGMA table_info(tasks)").fetchall()}
        for col, ddl in _TASK_MIGRATIONS.items():
            if col not in cols:
                self._conn.execute(f"ALTER TABLE tasks ADD COLUMN {col} {ddl}")
        # Sync existing preferences rows into user_preferences if not yet present
        self._conn.execute(
            "INSERT OR IGNORE INTO user_preferences(key, value, updated_at) "
            "SELECT key, value, updated_at FROM preferences"
        )

    # ------------------------------------------------------------------ core
    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            return self._conn.execute(sql, tuple(params))

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(sql, tuple(params)).fetchall()
        return [dict(r) for r in rows]

    def query_one(self, sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(sql, tuple(params)).fetchone()
        return dict(row) if row else None

    def transaction(self):
        return _Transaction(self)

    # --------------------------------------------------------- key/value
    def get_kv(self, table: str) -> dict[str, Any]:
        assert table in ("settings", "preferences", "user_preferences")
        out: dict[str, Any] = {}
        for row in self.query(f"SELECT key, value FROM {table}"):
            try:
                out[row["key"]] = json.loads(row["value"])
            except json.JSONDecodeError:
                out[row["key"]] = row["value"]
        return out

    def set_kv(self, table: str, values: dict[str, Any]) -> None:
        assert table in ("settings", "preferences", "user_preferences")
        now = utcnow()
        with self.transaction():
            for key, value in values.items():
                encoded = json.dumps(value)
                self.execute(
                    f"INSERT INTO {table}(key, value, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                    (key, encoded, now),
                )
                if table in ("preferences", "user_preferences"):
                    other = "user_preferences" if table == "preferences" else "preferences"
                    self.execute(
                        f"INSERT INTO {other}(key, value, updated_at) VALUES (?, ?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                        (key, encoded, now),
                    )

    def delete_kv(self, table: str, key: str) -> None:
        assert table in ("settings", "preferences", "user_preferences")
        self.execute(f"DELETE FROM {table} WHERE key=?", (key,))

    # --------------------------------------------------------------- audit
    def audit(self, event: str, **details: Any) -> None:
        self.execute(
            "INSERT INTO audit_log(ts, event, details) VALUES (?, ?, ?)",
            (utcnow(), event, json.dumps(details, default=str)[:10000]),
        )

    def close(self) -> None:
        with self._lock:
            self._conn.close()


class _Transaction:
    def __init__(self, db: Database):
        self.db = db

    def __enter__(self):
        self.db._lock.acquire()
        self.db._conn.execute("BEGIN")
        return self.db

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                self.db._conn.execute("COMMIT")
            else:
                self.db._conn.execute("ROLLBACK")
        finally:
            self.db._lock.release()
        return False


db = Database(config.db_path)
