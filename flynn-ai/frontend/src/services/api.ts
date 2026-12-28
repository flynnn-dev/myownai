import type {
  AgentDelegationItem,
  AgentExecutionItem,
  AgentExecutorStatus,
  AgentTask,
  AIStatus,
  AppProfileItem,
  AuditEntry,
  AutomationLogItem,
  AutomationTask,
  AutomationWorkspaceItem,
  BrowserDownloadItem,
  BrowserPageIntelligence,
  BrowserState,
  BrowserTab,
  ChatResponse,
  CodeChangeItem,
  CodeReviewResult,
  DebugSession,
  DevCommandRecord,
  DevProject,
  DevTask,
  DuplicateGroup,
  ExecutionLog,
  FileSearchResult,
  FlynnPreferences,
  FlynnSettings,
  GitDiffResponse,
  GitStatusResponse,
  HistoryResponse,
  InstalledAppItem,
  LongTermMemoryEntry,
  MultimodalAsset,
  NotificationItem,
  NotificationSettingsData,
  PersonalMemoryItem,
  ProjectFileData,
  ProjectMemoryResponse,
  ProjectTreeNode,
  ResearchReportMeta,
  ResearchTask,
  RunningProcessItem,
  ScheduledTaskItem,
  ScreenIntelAnalysis,
  ScreenIntelCapture,
  ScreenWindowItem,
  ScreenshotData,
  SearchProviderInfo,
  SettingsResponse,
  SpecializedAgent,
  SystemResourcesDetail,
  SystemStatusResponse,
  TaskEvaluationItem,
  TaskItem,
  TestRunItem,
  TestRunResponse,
  ToolchainInfo,
  VisionAnalyzeResponse,
  VisionScreenshotResponse,
  VoiceCapabilities,
  VoiceSessionItem,
  VoiceSettingsData,
  WorkflowItem,
} from '../types/flynn'

export class ApiError extends Error {
  status: number
  payload: unknown

  constructor(status: number, message: string, payload?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.payload = payload
  }
}

let cachedToken: string | null = null
let pendingTokenPromise: Promise<string> | null = null

export async function fetchSessionToken(force = false): Promise<string> {
  if (cachedToken && !force) return cachedToken
  if (pendingTokenPromise && !force) return pendingTokenPromise

  pendingTokenPromise = (async () => {
    const res = await fetch('/api/session', { cache: 'no-store' })
    if (!res.ok) {
      throw new ApiError(res.status, 'Could not reach FLYNN backend session endpoint.')
    }
    const data = (await res.json()) as { token: string }
    cachedToken = data.token
    return data.token
  })()

  try {
    return await pendingTokenPromise
  } finally {
    pendingTokenPromise = null
  }
}

function extractErrorMessage(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== 'object') return fallback
  const obj = payload as Record<string, unknown>
  const detail = obj.detail
  if (typeof detail === 'string') return detail
  if (detail && typeof detail === 'object') {
    const d = detail as Record<string, unknown>
    if (typeof d.message === 'string') return d.message
  }
  if (Array.isArray(obj.errors) && obj.errors.length > 0) {
    const first = obj.errors[0] as Record<string, unknown>
    if (first && typeof first.message === 'string') {
      return first.field ? `${first.field}: ${first.message}` : first.message
    }
  }
  return fallback
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  retryOn401 = true,
): Promise<T> {
  const token = await fetchSessionToken()
  const headers = new Headers(options.headers)
  headers.set('X-Flynn-Token', token)
  if (options.body && !(options.body instanceof Blob) && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const res = await fetch(path, {
    ...options,
    headers,
    cache: 'no-store',
  })

  if (res.status === 401 && retryOn401) {
    await fetchSessionToken(true)
    return request<T>(path, options, false)
  }

  let payload: unknown = null
  const contentType = res.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    payload = await res.json().catch(() => null)
  } else {
    const text = await res.text().catch(() => '')
    payload = text ? { detail: text } : null
  }

  if (!res.ok) {
    throw new ApiError(
      res.status,
      extractErrorMessage(payload, `Request failed (${res.status})`),
      payload,
    )
  }
  return payload as T
}

export const api = {
  health: async () => {
    const res = await fetch('/api/health', { cache: 'no-store' })
    if (!res.ok) throw new ApiError(res.status, 'Backend offline')
    return (await res.json()) as { status: string; name: string; version: string; uptime_s: number }
  },

  getSystem: (force = false) =>
    request<SystemStatusResponse>(`/api/system?force=${force ? 'true' : 'false'}`),

  getScreenshot: (maxWidth = 1600, quality = 78) =>
    request<ScreenshotData>(`/api/screenshot?max_width=${maxWidth}&quality=${quality}`),

  // Stage 2 Desktop Vision
  getVisionScreenshot: (maxWidth = 1280, quality = 75, includeElements = true) =>
    request<VisionScreenshotResponse>(
      `/api/vision/screenshot?max_width=${maxWidth}&quality=${quality}&include_elements=${includeElements}`,
    ),

  analyzeVision: (prompt?: string, useAi = true) =>
    request<VisionAnalyzeResponse>('/api/vision/analyze', {
      method: 'POST',
      body: JSON.stringify({ prompt: prompt || null, use_ai: useAi }),
    }),

  chat: (
    message: string,
    conversationId: number | null,
    attachScreenshot?: boolean,
    autonomous?: boolean,
    research?: boolean,
    developer?: boolean,
    projectId?: number | null,
    automation?: boolean,
  ) =>
    request<ChatResponse>('/api/chat', {
      method: 'POST',
      body: JSON.stringify({
        message,
        conversation_id: conversationId,
        ...(attachScreenshot === undefined ? {} : { attach_screenshot: attachScreenshot }),
        ...(autonomous === undefined ? {} : { autonomous }),
        ...(research === undefined ? {} : { research }),
        ...(developer === undefined ? {} : { developer }),
        ...(automation === undefined ? {} : { automation }),
        ...(projectId ? { project_id: projectId } : {}),
      }),
    }),

  transcribeAudio: (audio: Blob, language?: string) => {
    const qs = language ? `?language=${encodeURIComponent(language)}` : ''
    return request<{ text: string }>(`/api/voice/transcribe${qs}`, {
      method: 'POST',
      headers: {
        'Content-Type': audio.type || 'audio/webm',
      },
      body: audio,
    })
  },

  // Stage 1 Actions
  getTasks: (limit = 30) =>
    request<{ tasks: TaskItem[]; executor: SystemStatusResponse['app']['executor'] }>(
      `/api/actions/tasks?limit=${limit}`,
    ),

  getTask: (taskId: number) => request<TaskItem>(`/api/actions/tasks/${taskId}`),

  deleteTaskHistory: () => request<{ deleted: number }>('/api/actions/tasks', { method: 'DELETE' }),

  approveTask: (taskId: number, confirmDestructive = false) =>
    request<TaskItem>('/api/actions/approve', {
      method: 'POST',
      body: JSON.stringify({ task_id: taskId, confirm_destructive: confirmDestructive }),
    }),

  rejectTask: (taskId: number, reason?: string) =>
    request<TaskItem>('/api/actions/reject', {
      method: 'POST',
      body: JSON.stringify({ task_id: taskId, reason: reason || null }),
    }),

  executeTask: (taskId: number) =>
    request<TaskItem>('/api/actions/execute', {
      method: 'POST',
      body: JSON.stringify({ task_id: taskId }),
    }),

  emergencyStop: () =>
    request<{ stopped: boolean; task_id: number | null; at: string }>('/api/actions/stop', {
      method: 'POST',
    }),

  // Stage 2 Autonomous Agent
  planAutonomousTask: (goal: string, conversationId: number | null, includeVision = true) =>
    request<{ task: AgentTask; provider: ChatResponse['provider'] }>('/api/agent/plan', {
      method: 'POST',
      body: JSON.stringify({ goal, conversation_id: conversationId, include_vision: includeVision }),
    }),

  startAutonomousTask: (taskId: number) =>
    request<AgentTask>('/api/agent/start', {
      method: 'POST',
      body: JSON.stringify({ task_id: taskId }),
    }),

  getAutonomousTasks: (limit = 25) =>
    request<{ tasks: AgentTask[]; executor: AgentExecutorStatus }>(`/api/agent/tasks?limit=${limit}`),

  getAutonomousTask: (taskId: number) => request<AgentTask>(`/api/agent/tasks/${taskId}`),

  deleteAutonomousHistory: () => request<{ deleted: number }>('/api/agent/tasks', { method: 'DELETE' }),

  approveAutonomousTask: (taskId: number, approveHighRisk = false) =>
    request<AgentTask>(`/api/agent/tasks/${taskId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ approve_high_risk: approveHighRisk }),
    }),

  rejectAutonomousTask: (taskId: number, reason?: string) =>
    request<AgentTask>(`/api/agent/tasks/${taskId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ reason: reason || null }),
    }),

  pauseAutonomousTask: (taskId: number) =>
    request<AgentTask>(`/api/agent/tasks/${taskId}/pause`, { method: 'POST' }),

  resumeAutonomousTask: (taskId: number) =>
    request<AgentTask>(`/api/agent/tasks/${taskId}/resume`, { method: 'POST' }),

  stopAutonomousTask: (taskId: number) =>
    request<AgentTask>(`/api/agent/tasks/${taskId}/stop`, { method: 'POST' }),

  getAutonomousLogs: (taskId: number) =>
    request<{ logs: ExecutionLog[] }>(`/api/agent/tasks/${taskId}/logs`),

  // Stage 3 Browser Automation
  browserStatus: () =>
    request<BrowserState & { tabs: BrowserTab[]; active_tab: number }>('/api/browser/status'),

  browserLaunch: (headless?: boolean, persistent = false) =>
    request<BrowserState>('/api/browser/launch', {
      method: 'POST',
      body: JSON.stringify({ ...(headless === undefined ? {} : { headless }), persistent }),
    }),

  browserClose: () => request<{ open: boolean }>('/api/browser/close', { method: 'POST' }),

  browserNavigate: (url: string, persistent?: boolean) =>
    request<{ url: string; title: string; detail: string; challenge: { kind: string; message: string } | null }>(
      '/api/browser/navigate',
      {
        method: 'POST',
        body: JSON.stringify({ url, ...(persistent === undefined ? {} : { persistent }) }),
      },
    ),

  browserTabs: () => request<{ tabs: BrowserTab[]; active_tab: number }>('/api/browser/tabs'),

  browserNewTab: (url?: string) =>
    request<{ index: number; url: string; title: string; tabs: BrowserTab[] }>('/api/browser/tabs/new', {
      method: 'POST',
      body: JSON.stringify({ url: url || null }),
    }),

  browserSwitchTab: (index: number) =>
    request<{ index: number; url: string; title: string; tabs: BrowserTab[] }>('/api/browser/tabs/switch', {
      method: 'POST',
      body: JSON.stringify({ index }),
    }),

  browserCloseTab: (index?: number) =>
    request<{ closed: number; active_tab: number; tabs: BrowserTab[] }>('/api/browser/tabs/close', {
      method: 'POST',
      body: JSON.stringify(index === undefined ? {} : { index }),
    }),

  browserPage: () => request<BrowserPageIntelligence>('/api/browser/page'),

  browserScreenshot: () =>
    request<{ image: string; mime: string; width: number; height: number; url: string; title: string; timestamp: string }>(
      '/api/browser/screenshot',
    ),

  browserInteract: (payload: {
    action: 'click' | 'fill' | 'select' | 'scroll' | 'back' | 'forward' | 'refresh' | 'screenshot' | 'submit'
    selector?: string
    value?: string
    direction?: 'up' | 'down'
    amount?: number
    approved?: boolean
  }) =>
    request<Record<string, unknown>>('/api/browser/interact', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  browserDownload: (url: string, confirmExecutable = false) =>
    request<BrowserDownloadItem>('/api/browser/download', {
      method: 'POST',
      body: JSON.stringify({ url, confirm_executable: confirmExecutable }),
    }),

  browserDownloads: (limit = 30) =>
    request<{ downloads: BrowserDownloadItem[] }>(`/api/browser/downloads?limit=${limit}`),

  // Stage 3 Web Research & Comparison
  researchProviders: () => request<{ providers: SearchProviderInfo[] }>('/api/research/providers'),

  startResearch: (objective: string, conversationId: number | null, maxSources = 5) =>
    request<ResearchTask>('/api/research/start', {
      method: 'POST',
      body: JSON.stringify({
        objective,
        conversation_id: conversationId,
        max_sources: maxSources,
        background: true,
      }),
    }),

  compareResearch: (payload: {
    objective: string
    subjects?: string[]
    criteria?: string[]
    max_sources?: number
  }) =>
    request<ResearchTask>('/api/research/compare', {
      method: 'POST',
      body: JSON.stringify({ ...payload, background: true }),
    }),

  getResearchTasks: (limit = 25) =>
    request<{ tasks: ResearchTask[] }>(`/api/research/tasks?limit=${limit}`),

  getResearchTask: (taskId: number) => request<ResearchTask>(`/api/research/tasks/${taskId}`),

  cancelResearchTask: (taskId: number) =>
    request<ResearchTask>(`/api/research/tasks/${taskId}/cancel`, { method: 'POST' }),

  getResearchReports: (limit = 30) =>
    request<{ reports: ResearchReportMeta[] }>(`/api/research/reports?limit=${limit}`),

  exportResearchReport: (taskId: number, format: 'markdown' | 'html' | 'pdf') =>
    request<ResearchReportMeta>('/api/research/reports/export', {
      method: 'POST',
      body: JSON.stringify({ task_id: taskId, format }),
    }),

  // History & Settings
  getHistory: (conversationId?: number | null) => {
    const qs = conversationId ? `?conversation_id=${conversationId}` : ''
    return request<HistoryResponse>(`/api/history${qs}`)
  },

  newConversation: () =>
    request<{ conversation_id: number }>('/api/history/new', { method: 'POST' }),

  deleteHistory: (conversationId?: number | null) => {
    const qs = conversationId ? `?conversation_id=${conversationId}` : ''
    return request<{ deleted: number }>(`/api/history${qs}`, { method: 'DELETE' })
  },

  getSettings: () => request<SettingsResponse>('/api/settings'),

  updateSettings: (payload: {
    settings?: Partial<FlynnSettings>
    preferences?: Partial<FlynnPreferences>
  }) =>
    request<SettingsResponse>('/api/settings', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  resetSettings: () => request<SettingsResponse>('/api/settings/reset', { method: 'POST' }),

  getProvidersStatus: (force = false) =>
    request<AIStatus>(`/api/providers/status?force=${force ? 'true' : 'false'}`),

  getProviderModels: (name: 'cloud' | 'local') =>
    request<{ provider: string; models: string[] }>(`/api/providers/${name}/models`),

  getAudit: (limit = 60) => request<{ entries: AuditEntry[] }>(`/api/audit?limit=${limit}`),

  // Stage 4 Developer Workspace
  devToolchain: (force = false) =>
    request<ToolchainInfo>(`/api/developer/toolchain?force=${force ? 'true' : 'false'}`),

  devProjects: () => request<{ projects: DevProject[] }>('/api/developer/projects'),

  devRegisterProject: (payload: { path: string; name?: string; description?: string }) =>
    request<DevProject>('/api/developer/projects/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  devCreateProject: (payload: {
    name: string
    stack: 'react-ts-tailwind' | 'python-fastapi' | 'node-express' | 'php-laravel' | 'blank'
    description?: string
    initialize_git?: boolean
  }) =>
    request<DevProject>('/api/developer/projects/create', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  devProjectDetail: (projectId: number) =>
    request<
      DevProject & {
        architecture: ProjectMemoryResponse['architecture']
        recent_changes: CodeChangeItem[]
        test_frameworks: string[]
        git: GitStatusResponse
      }
    >(`/api/developer/projects/${projectId}`),

  devUnregisterProject: (projectId: number) =>
    request<{ unregistered: boolean }>(`/api/developer/projects/${projectId}`, { method: 'DELETE' }),

  devProjectFiles: (projectId: number, query?: string) => {
    const qs = query ? `?q=${encodeURIComponent(query)}` : ''
    return request<{
      project_id: number
      tree?: ProjectTreeNode[]
      recent_changes?: CodeChangeItem[]
      matches?: Array<{ rel_path: string; line: number; preview: string }>
    }>(`/api/developer/projects/${projectId}/files${qs}`)
  },

  devReadFile: (projectId: number, path: string) =>
    request<ProjectFileData>(`/api/developer/projects/${projectId}/file?path=${encodeURIComponent(path)}`),

  devCreateFile: (projectId: number, path: string, content: string, overwrite = false) =>
    request<{ rel_path: string; diff: string }>(`/api/developer/projects/${projectId}/file/create`, {
      method: 'POST',
      body: JSON.stringify({ path, content, overwrite }),
    }),

  devUpdateFile: (projectId: number, path: string, content: string) =>
    request<{ rel_path: string; diff: string }>(`/api/developer/projects/${projectId}/file/update`, {
      method: 'PUT',
      body: JSON.stringify({ path, content }),
    }),

  devCreateFolder: (projectId: number, path: string) =>
    request<{ rel_path: string; created: boolean }>(`/api/developer/projects/${projectId}/folder/create`, {
      method: 'POST',
      body: JSON.stringify({ path }),
    }),

  devAnalyzeProject: (projectId: number) =>
    request<{ project: DevProject; architecture: ProjectMemoryResponse['architecture']; test_frameworks: string[] }>(
      '/api/developer/analyze',
      { method: 'POST', body: JSON.stringify({ project_id: projectId }) },
    ),

  devTasks: (projectId?: number | null) => {
    const qs = projectId ? `?project_id=${projectId}` : ''
    return request<{ tasks: DevTask[] }>(`/api/developer/tasks${qs}`)
  },

  devCreateTask: (payload: { objective: string; project_id?: number | null; task_type?: string }) =>
    request<DevTask>('/api/developer/tasks', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  devApproveTask: (taskId: number, approveCommands = true) =>
    request<DevTask>(`/api/developer/tasks/${taskId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ approve_commands: approveCommands, background: true }),
    }),

  devCancelTask: (taskId: number) =>
    request<DevTask>(`/api/developer/tasks/${taskId}/cancel`, { method: 'POST' }),

  devExecuteCommand: (payload: {
    project_id: number
    command: string | string[]
    approved?: boolean
    background?: boolean
  }) =>
    request<DevCommandRecord>('/api/developer/commands/execute', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  devCancelCommand: (commandId: string) =>
    request<DevCommandRecord>(`/api/developer/commands/${encodeURIComponent(commandId)}/cancel`, {
      method: 'POST',
    }),

  devCommandHistory: (projectId?: number | null) => {
    const qs = projectId ? `?project_id=${projectId}` : ''
    return request<{ commands: DevCommandRecord[]; running: number }>(`/api/developer/commands/history${qs}`)
  },

  devRunTests: (projectId: number, scope: 'unit' | 'integration' | 'build' | 'all' = 'all') =>
    request<TestRunResponse>('/api/developer/tests/run', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, scope }),
    }),

  devTestHistory: (projectId?: number | null) => {
    const qs = projectId ? `?project_id=${projectId}` : ''
    return request<{ results: TestRunItem[] }>(`/api/developer/tests/history${qs}`)
  },

  devReviewCode: (projectId: number, useAi = true) =>
    request<CodeReviewResult>('/api/developer/review', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, use_ai: useAi }),
    }),

  devDebugAnalyze: (projectId: number, errorText: string, objective?: string) =>
    request<DebugSession>('/api/developer/debug/analyze', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, error_text: errorText, objective }),
    }),

  devDebugApply: (debugId: number, approved: boolean) =>
    request<DebugSession>(`/api/developer/debug/${debugId}/apply`, {
      method: 'POST',
      body: JSON.stringify({ approved, run_verification: true }),
    }),

  devDebugHistory: (projectId?: number | null) => {
    const qs = projectId ? `?project_id=${projectId}` : ''
    return request<{ sessions: DebugSession[] }>(`/api/developer/debug/history${qs}`)
  },

  devGitStatus: (projectId: number) =>
    request<GitStatusResponse>(`/api/developer/git/status?project_id=${projectId}`),

  devGitDiff: (projectId: number, staged = false, path?: string) => {
    const pqs = path ? `&path=${encodeURIComponent(path)}` : ''
    return request<GitDiffResponse>(`/api/developer/git/diff?project_id=${projectId}&staged=${staged}${pqs}`)
  },

  devGitBranch: (projectId: number, name: string) =>
    request<GitStatusResponse>('/api/developer/git/branch', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, name, checkout: true, approved: true }),
    }),

  devGitCheckpoint: (projectId: number, label = 'flynn-checkpoint') =>
    request<{ created: boolean; snapshot_hash: string | null; dirty_files: string[] }>(
      '/api/developer/git/checkpoint',
      { method: 'POST', body: JSON.stringify({ project_id: projectId, label }) },
    ),

  devGitCommit: (projectId: number, message: string, approved: boolean) =>
    request<{ committed: boolean; commit_hash: string | null; status: GitStatusResponse }>(
      '/api/developer/git/commit',
      { method: 'POST', body: JSON.stringify({ project_id: projectId, message, approved }) },
    ),

  devGitPush: (projectId: number, approved: boolean, branch?: string) =>
    request<{ pushed: boolean; output: string }>('/api/developer/git/push', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, approved, branch: branch || null }),
    }),

  // Stage 5 Automation & Productivity
  autoTasks: () => request<{ tasks: AutomationTask[] }>('/api/automation/tasks'),
  autoCreateTask: (instruction: string) =>
    request<AutomationTask>('/api/automation/tasks', {
      method: 'POST',
      body: JSON.stringify({ instruction }),
    }),
  autoApproveTask: (taskId: number, approveHighRisk = false) =>
    request<AutomationTask>(`/api/automation/tasks/${taskId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ approve_high_risk: approveHighRisk, background: true }),
    }),
  autoRejectTask: (taskId: number) =>
    request<AutomationTask>(`/api/automation/tasks/${taskId}/reject`, { method: 'POST' }),
  autoPauseTask: (taskId: number) =>
    request<AutomationTask>(`/api/automation/tasks/${taskId}/pause`, { method: 'POST' }),
  autoResumeTask: (taskId: number) =>
    request<AutomationTask>(`/api/automation/tasks/${taskId}/resume`, { method: 'POST' }),
  autoCancelTask: (taskId: number) =>
    request<AutomationTask>(`/api/automation/tasks/${taskId}/cancel`, { method: 'POST' }),
  autoLogs: (taskId?: number) => {
    const qs = taskId ? `?task_id=${taskId}` : ''
    return request<{ logs: AutomationLogItem[] }>(`/api/automation/logs${qs}`)
  },

  workflows: () => request<{ workflows: WorkflowItem[] }>('/api/workflows'),
  createWorkflow: (payload: {
    name: string
    description?: string
    trigger_type?: string
    conditions?: Array<Record<string, unknown>>
    steps: Array<{ action_type: string; params: Record<string, unknown>; description: string }>
    enabled?: boolean
  }) =>
    request<WorkflowItem>('/api/workflows', { method: 'POST', body: JSON.stringify(payload) }),
  updateWorkflow: (workflowId: number, payload: Partial<WorkflowItem>) =>
    request<WorkflowItem>(`/api/workflows/${workflowId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteWorkflow: (workflowId: number) =>
    request<{ deleted: boolean }>(`/api/workflows/${workflowId}`, { method: 'DELETE' }),
  runWorkflow: (workflowId: number, autoApproveLow = true) =>
    request<{ executed: boolean; reason?: string; task?: AutomationTask }>(
      `/api/workflows/${workflowId}/run`,
      { method: 'POST', body: JSON.stringify({ auto_approve_low: autoApproveLow, background: true }) },
    ),

  schedulerTasks: () => request<{ tasks: ScheduledTaskItem[] }>('/api/scheduler/tasks'),
  createSchedule: (payload: {
    name: string
    schedule_type: 'once' | 'daily' | 'weekly' | 'monthly' | 'custom_interval'
    schedule_config: Record<string, unknown>
    timezone: string
    instruction: string
    requires_approval?: boolean
  }) =>
    request<ScheduledTaskItem>('/api/scheduler/tasks', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateSchedule: (taskId: number, payload: Record<string, unknown>) =>
    request<ScheduledTaskItem>(`/api/scheduler/tasks/${taskId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteSchedule: (taskId: number) =>
    request<{ deleted: boolean }>(`/api/scheduler/tasks/${taskId}`, { method: 'DELETE' }),
  runScheduleNow: (taskId: number) =>
    request<{ skipped: boolean; result?: string; schedule: ScheduledTaskItem }>(
      `/api/scheduler/tasks/${taskId}/run-now`,
      { method: 'POST' },
    ),

  fileWorkspaces: () => request<{ workspaces: AutomationWorkspaceItem[] }>('/api/files/workspaces'),
  addFileWorkspace: (path: string, name?: string) =>
    request<AutomationWorkspaceItem>('/api/files/workspaces', {
      method: 'POST',
      body: JSON.stringify({ path, name }),
    }),
  searchFiles: (directory: string, q?: string, extension?: string, minSizeMb?: number) => {
    const p = new URLSearchParams({ directory })
    if (q) p.set('q', q)
    if (extension) p.set('extension', extension)
    if (minSizeMb && minSizeMb > 0) p.set('min_size_bytes', String(Math.round(minSizeMb * 1024 * 1024)))
    return request<{ directory: string; scanned: number; files: FileSearchResult[] }>(`/api/files/search?${p}`)
  },
  findDuplicates: (directory: string, extension?: string) => {
    const p = new URLSearchParams({ directory })
    if (extension) p.set('extension', extension)
    return request<{ group_count: number; reclaimable_bytes: number; groups: DuplicateGroup[] }>(
      `/api/files/duplicates?${p}`,
    )
  },
  organizeFiles: (payload: {
    directory: string
    categories?: string[]
    preview_only: boolean
    create_backup?: boolean
    approved?: boolean
  }) =>
    request<{
      planned_count?: number
      planned?: Array<{ src: string; dst: string; category: string; collision: boolean }>
      moved_count?: number
      backup_dir?: string | null
    }>('/api/files/organize', { method: 'POST', body: JSON.stringify(payload) }),
  summarizeDoc: (path: string) =>
    request<{ path: string; name: string; summary: string }>('/api/files/summarize', {
      method: 'POST',
      body: JSON.stringify({ path }),
    }),

  runningApps: (sortBy: 'ram' | 'cpu' = 'ram') =>
    request<{ total_processes: number; processes: RunningProcessItem[] }>(
      `/api/apps/running?sort_by=${sortBy}&limit=30`,
    ),
  installedApps: () =>
    request<{ approved_apps: InstalledAppItem[]; system_apps: Array<{ name: string; version: string }> }>(
      '/api/apps/installed',
    ),
  launchApp: (app: string) =>
    request<{ launched: boolean; label: string; pid: number }>('/api/apps/launch', {
      method: 'POST',
      body: JSON.stringify({ app }),
    }),
  closeApp: (payload: { pid?: number; name?: string; force?: boolean; approved: boolean }) =>
    request<{ closed: Array<{ pid: number; name: string; status: string }> }>('/api/apps/close', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  appProfiles: () => request<{ profiles: AppProfileItem[] }>('/api/apps/profiles'),
  launchAppProfile: (name: string) =>
    request<{ profile: string }>(`/api/apps/profiles/${encodeURIComponent(name)}/launch`, {
      method: 'POST',
    }),

  clipboardStatus: () => request<{ enabled: boolean }>('/api/clipboard/status'),
  setClipboardEnabled: (enabled: boolean) =>
    request<{ enabled: boolean }>('/api/clipboard/settings', {
      method: 'PUT',
      body: JSON.stringify({ enabled }),
    }),
  processClipboard: (payload: {
    action: 'read' | 'summarize' | 'rewrite' | 'translate' | 'format_code' | 'generate_reply' | 'save_snippet'
    permission_granted: boolean
    target_language?: string
    save_snippet?: boolean
    snippet_title?: string
  }) =>
    request<{ action: string; text: string; result: string; contains_secret: boolean; saved: boolean }>(
      '/api/clipboard/process',
      { method: 'POST', body: JSON.stringify(payload) },
    ),

  personalMemory: (category?: string, q?: string) => {
    const p = new URLSearchParams()
    if (category) p.set('category', category)
    if (q) p.set('q', q)
    const qs = p.toString() ? `?${p}` : ''
    return request<{ items: PersonalMemoryItem[]; categories: string[] }>(`/api/memory/preferences${qs}`)
  },
  addPersonalMemory: (payload: { category: string; title: string; content: string; key?: string }) =>
    request<PersonalMemoryItem>('/api/memory/preferences', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deletePersonalMemory: (memoryId: number) =>
    request<{ deleted: boolean }>(`/api/memory/preferences/${memoryId}`, { method: 'DELETE' }),

  // Stage 6 Ultimate: Voice
  voiceCapabilities: () => request<VoiceCapabilities>('/api/voice/capabilities'),
  voiceSessionStatus: () =>
    request<{ active: boolean; session: VoiceSessionItem | null; recent: VoiceSessionItem[]; interrupt_count: number }>(
      '/api/voice/session/status',
    ),
  voiceSessionStart: (payload: {
    mic_permission_granted: boolean
    mode: 'push_to_talk' | 'hands_free'
    input_device?: string
    output_device?: string
    wake_word_enabled?: boolean
  }) =>
    request<{ session: VoiceSessionItem }>('/api/voice/session/start', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  voiceSessionStop: (sessionUid?: string) =>
    request<{ stopped: boolean }>('/api/voice/session/stop', {
      method: 'POST',
      body: JSON.stringify({ session_uid: sessionUid || null }),
    }),
  voiceInterrupt: (reason = 'user') =>
    request<{ interrupted: boolean }>('/api/voice/interrupt', {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),
  voiceSpeak: (payload: { text: string; engine?: 'browser' | 'windows_sapi' | 'gemini_tts'; voice?: string; rate?: number }) =>
    request<{ engine: string; text: string; audio_b64: string | null; mime: string | null; fallback_reason?: string }>(
      '/api/voice/speak',
      { method: 'POST', body: JSON.stringify(payload) },
    ),
  voiceSettings: () => request<{ settings: VoiceSettingsData }>('/api/voice/settings'),
  updateVoiceSettings: (payload: Partial<VoiceSettingsData>) =>
    request<{ settings: VoiceSettingsData }>('/api/voice/settings', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  // Stage 6 Ultimate: Multimodal Perception
  uploadMultimodal: (file: File, kind?: 'image' | 'document' | 'audio' | 'video') => {
    const fd = new FormData()
    fd.append('file', file)
    if (kind) fd.append('kind', kind)
    return request<{ asset: MultimodalAsset; cloud_disclosure: MultimodalAsset['cloud_disclosure'] }>(
      '/api/multimodal/upload',
      { method: 'POST', body: fd },
    )
  },
  multimodalAssets: (kind?: string) =>
    request<{ assets: MultimodalAsset[] }>(`/api/multimodal/assets${kind ? `?kind=${encodeURIComponent(kind)}` : ''}`),
  analyzeMultimodal: (payload: {
    asset_id: string
    prompt?: string
    task?: string
    disclosure_acknowledged: boolean
    use_ai?: boolean
    project_id?: number | null
  }) =>
    request<{ asset: MultimodalAsset; analysis: Record<string, unknown> }>('/api/multimodal/analyze', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deleteMultimodalAsset: (assetUid: string) =>
    request<{ deleted: boolean }>(`/api/multimodal/assets/${encodeURIComponent(assetUid)}`, { method: 'DELETE' }),

  // Stage 6 Ultimate: Screen Intelligence
  screenStatus: () => request<{ sharing_active: boolean; cached_captures: number }>('/api/screen/status'),
  screenWindows: () => request<{ windows: ScreenWindowItem[] }>('/api/screen/windows'),
  screenCapture: (payload: {
    mode: 'desktop' | 'window' | 'region'
    hwnd?: number | null
    window_query?: string
    region?: { left: number; top: number; width: number; height: number }
  }) =>
    request<ScreenIntelCapture>('/api/screen/capture', { method: 'POST', body: JSON.stringify(payload) }),
  screenAnalyze: (payload: {
    capture_id?: string | null
    mode?: 'desktop' | 'window' | 'region'
    prompt?: string
    use_ai?: boolean
    include_ocr?: boolean
    disclosure_acknowledged: boolean
  }) =>
    request<ScreenIntelAnalysis>('/api/screen/analyze', { method: 'POST', body: JSON.stringify(payload) }),
  screenStopSharing: () => request<{ sharing_active: boolean; cleared_captures: number }>('/api/screen/stop-sharing', { method: 'POST' }),

  // Stage 6 Ultimate: Context & Long-Term Memory
  contextCurrent: (query?: string, conversationId?: number | null) => {
    const p = new URLSearchParams()
    if (query) p.set('query', query)
    if (conversationId) p.set('conversation_id', String(conversationId))
    return request<Record<string, unknown>>(`/api/context/current${p.toString() ? `?${p}` : ''}`)
  },
  contextSettings: () => request<{ settings: Record<string, unknown> }>('/api/context/settings'),
  updateContextSettings: (payload: Record<string, unknown>) =>
    request<{ settings: Record<string, unknown> }>('/api/context/settings', { method: 'PUT', body: JSON.stringify(payload) }),
  ltMemoryList: (category?: string) =>
    request<{ items: LongTermMemoryEntry[]; categories: string[] }>(
      `/api/memory${category ? `?category=${encodeURIComponent(category)}` : ''}`,
    ),
  ltMemorySearch: (q: string, category?: string, semantic = true) => {
    const p = new URLSearchParams({ q, semantic: String(semantic) })
    if (category) p.set('category', category)
    return request<{ items: LongTermMemoryEntry[]; count: number }>(`/api/memory/search?${p}`)
  },
  ltMemoryCreate: (payload: { category: string; title: string; content: string; tags?: string[]; importance?: number; ttl_days?: number }) =>
    request<{ item: LongTermMemoryEntry }>('/api/memory', { method: 'POST', body: JSON.stringify(payload) }),
  ltMemoryUpdate: (id: number, payload: Partial<LongTermMemoryEntry>) =>
    request<{ item: LongTermMemoryEntry }>(`/api/memory/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  ltMemoryDelete: (id: number) => request<{ deleted: boolean }>(`/api/memory/${id}`, { method: 'DELETE' }),
  ltMemoryExport: (fmt: 'json' | 'markdown' = 'json') =>
    request<{ format: string; count: number; content?: string; entries?: LongTermMemoryEntry[] }>(`/api/memory/export?format=${fmt}`),

  // Stage 6 Ultimate: Multi-Agent Orchestration & Evaluations
  agentsList: () => request<{ agents: SpecializedAgent[]; tools: Array<Record<string, unknown>> }>('/api/agents'),
  agentUpdate: (agentId: string, payload: Partial<SpecializedAgent>) =>
    request<{ agent: SpecializedAgent }>(`/api/agents/${encodeURIComponent(agentId)}`, { method: 'PUT', body: JSON.stringify(payload) }),
  agentExecutions: () => request<{ executions: AgentExecutionItem[] }>('/api/agents/executions'),
  agentDelegations: () => request<{ delegations: AgentDelegationItem[] }>('/api/agents/delegations'),
  agentEvaluations: () => request<{ evaluations: TaskEvaluationItem[] }>('/api/agents/evaluations'),
  agentExecute: (payload: { goal: string; agent_id?: string | null; conversation_id?: number | null; auto_approve_low?: boolean }) =>
    request<{ execution: AgentExecutionItem }>('/api/agents/execute', { method: 'POST', body: JSON.stringify(payload) }),
  agentApproveExec: (execId: number, approveHighRisk = false) =>
    request<{ execution: AgentExecutionItem }>(`/api/agents/executions/${execId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ approve_high_risk: approveHighRisk }),
    }),
  agentCancelExec: (execId: number) =>
    request<{ execution: AgentExecutionItem }>(`/api/agents/executions/${execId}/cancel`, { method: 'POST' }),

  // Stage 6 Ultimate: Notifications & Resources
  notifications: (unreadOnly = false) =>
    request<{ notifications: NotificationItem[]; unread_count: number }>(`/api/notifications?unread_only=${unreadOnly}`),
  markNotificationsRead: (payload: { notification_id?: number; all?: boolean }) =>
    request<{ updated: number; unread_count: number }>('/api/notifications/read', { method: 'POST', body: JSON.stringify(payload) }),
  deleteNotification: (id: number) => request<{ deleted: boolean }>(`/api/notifications/${id}`, { method: 'DELETE' }),
  notificationSettings: () => request<{ settings: NotificationSettingsData }>('/api/notifications/settings'),
  updateNotificationSettings: (payload: Partial<NotificationSettingsData>) =>
    request<{ settings: NotificationSettingsData }>('/api/notifications/settings', { method: 'PUT', body: JSON.stringify(payload) }),
  checkNotificationsNow: () => request<{ emitted: NotificationItem[]; count: number }>('/api/notifications/check', { method: 'POST' }),
  systemResources: () => request<SystemResourcesDetail>('/api/system/resources'),
  systemCleanup: () => request<Record<string, unknown>>('/api/system/cleanup', { method: 'POST' }),

  // Stage 6 Ultimate: SSE Streaming Chat
  chatStream: async (
    payload: { message: string; conversation_id?: number | null; orchestrate?: boolean; project_id?: number | null; multimodal_asset_ids?: string[] },
    onEvent: (event: string, data: Record<string, unknown>) => void,
  ): Promise<void> => {
    const token = await fetchSessionToken()
    const res = await fetch('/api/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Flynn-Token': token },
      body: JSON.stringify(payload),
    })
    if (!res.ok || !res.body) {
      throw new ApiError(res.status, `Streaming chat failed (${res.status})`)
    }
    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const parts = buffer.split('\n\n')
      buffer = parts.pop() || ''
      for (const block of parts) {
        let evName = 'message'
        let dataLine = ''
        for (const line of block.split('\n')) {
          if (line.startsWith('event:')) evName = line.slice(6).trim()
          else if (line.startsWith('data:')) dataLine += line.slice(5).trim()
        }
        if (dataLine) {
          try {
            onEvent(evName, JSON.parse(dataLine) as Record<string, unknown>)
          } catch {
            // ignore malformed SSE chunk
          }
        }
      }
    }
  },
}
