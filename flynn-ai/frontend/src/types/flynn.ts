export type ProviderMode = 'cloud' | 'local' | 'hybrid'

export interface ProviderStatus {
  name: 'cloud' | 'local' | string
  label: string
  configured: boolean
  available: boolean
  model: string
  detail: string
  latency_ms: number | null
  checked_at: number
}

export interface AIStatus {
  mode: ProviderMode
  order: string[]
  active: string | null
  active_label: string | null
  active_model: string | null
  providers: Record<string, ProviderStatus>
  last_used: {
    provider: string
    model: string
    latency_ms: number
    at: number
    fallback_used: boolean
  } | null
}

export interface GpuInfo {
  name: string
  vram_total_mb: number
  vram_used_mb: number
  utilization_percent: number
  temperature_c: number
}

export interface SystemResources {
  cpu: {
    percent: number
    cores: number
    physical_cores: number | null
  }
  ram: {
    percent: number
    used_gb: number
    total_gb: number
  }
  gpu?: GpuInfo | null
  disk: {
    percent: number
    used_gb: number
    total_gb: number
  } | null
  process: {
    cpu_percent: number
    memory_mb: number
  }
  history: {
    cpu: number[]
    ram: number[]
    gpu?: number[]
  }
  uptime_s: number
  sampled_at: number
}

export interface ExecutorStatus {
  busy: boolean
  current_task_id: number | null
  current_action: string | null
  last_stop_at: string | null
}

export interface AgentExecutorStatus {
  busy: boolean
  current_task_id: number | null
  current_step: string | null
  paused: boolean
}

export interface ActiveWindowInfo {
  hwnd: number
  title: string
  class_name: string
  pid: number
  process?: string
  rect?: { left: number; top: number; right: number; bottom: number; width: number; height: number } | null
  is_dashboard?: boolean
}

export interface BrowserState {
  open: boolean
  engine?: string
  headless?: boolean
  persistent?: boolean
  active_tab?: number
  tab_count?: number
  url: string | null
  title: string | null
}

export interface BrowserTab {
  index: number
  active: boolean
  url: string
  title: string
}

export interface BrowserPageIntelligence {
  url: string
  title: string
  author: string | null
  published_at: string | null
  headings: { level: string; text: string }[]
  tables: { headers: string[]; rows: string[][] }[]
  links: { text: string; href: string; domain: string }[]
  elements: { tag: string; role: string; type: string; label: string; selector: string; href: string }[]
  untrusted_text: string
  challenge: { kind: string; message: string; url: string } | null
  detail: string
}

export interface BrowserDownloadItem {
  id: number
  task_id: number | null
  url: string
  filename: string
  file_path: string
  content_type: string
  size_bytes: number
  status: string
  requires_confirmation: boolean
  approved: boolean
  error: string | null
  created_at: string
}

export interface SearchProviderInfo {
  id: string
  label: string
  configured: boolean
}

export interface ResearchClaim {
  claim: string
  category: 'fact' | 'assumption' | 'comparison' | string
  supported: boolean
  source_indices: number[]
  source_urls: string[]
}

export interface ComparisonCell {
  value: string
  status: 'found' | 'unavailable' | 'negative' | string
  source_urls: string[]
}

export interface ComparisonResult {
  summary: string
  subjects: string[]
  criteria: string[]
  rows: { criterion: string; cells: Record<string, ComparisonCell> }[]
  limitations: string[]
}

export interface ResearchSource {
  id: number
  research_task_id: number
  url: string
  normalized_url: string
  title: string
  domain: string
  source_type: string
  reliability_note: string
  author: string | null
  published_at: string | null
  snippet: string
  content_excerpt: string
  headings: { level: string; text: string }[]
  tables: { headers: string[]; rows: string[][] }[]
  links: { text: string; href: string; domain: string }[]
  accessed_at: string
}

export interface ResearchReportMeta {
  id: number
  research_task_id: number | null
  title: string
  objective?: string
  format: 'markdown' | 'html' | 'pdf' | string
  file_path: string | null
  content?: string
  created_at: string
}

export interface ResearchTask {
  id: number
  conversation_id: number | null
  objective: string
  mode: 'research' | 'compare' | 'workflow' | string
  status: 'PENDING' | 'PLANNING' | 'SEARCHING' | 'COLLECTING' | 'ANALYZING' | 'COMPLETED' | 'FAILED' | 'CANCELLED' | string
  search_provider: string | null
  queries: string[]
  summary: string
  analysis: {
    executive_summary?: string
    methodology?: string
    claims?: ResearchClaim[]
    disagreements?: string[]
    outdated_notes?: string[]
    limitations?: string[]
    analyzed_at?: string
  }
  comparison: ComparisonResult | Record<string, never>
  limitations: string
  report_markdown: string
  report_html: string
  error: string | null
  created_at: string
  updated_at: string
  sources: ResearchSource[]
  reports: ResearchReportMeta[]
}

export interface AppItem {
  key: string
  label: string
  installed: boolean
}

export interface SystemStatusResponse {
  resources: SystemResources
  app: {
    status: 'online' | 'offline'
    version: string
    uptime_s: number
    executor: ExecutorStatus
    agent_executor?: AgentExecutorStatus
    browser?: BrowserState
    active_window?: ActiveWindowInfo | null
    emergency_hotkey: string | null
    emergency_hotkey_error: string | null
    host: string
    port: number
  }
  ai: AIStatus
  screen: { width: number; height: number } | null
  apps: AppItem[]
}

export interface ScreenshotData {
  image: string
  mime: string
  width: number
  height: number
  image_width: number
  image_height: number
  bytes: number
  timestamp: string
}

export interface VisionElement {
  category: string
  control_type: string
  name: string
  class_name: string
  enabled: boolean
  rect: { left: number; top: number; right: number; bottom: number; width: number; height: number }
  center: { x: number; y: number }
}

export interface VisionScreenshotResponse {
  timestamp: string
  screen: { width: number; height: number }
  active_window: ActiveWindowInfo | null
  visible_windows: ActiveWindowInfo[]
  elements: VisionElement[]
  dialogs: VisionElement[]
  errors: VisionElement[]
  browser_tabs: VisionElement[]
  browser: BrowserState
  screenshot: ScreenshotData | null
}

export interface VisionAnalysisResult {
  summary: string
  active_application: string
  layout: string
  notable_elements: string[]
  dialogs_or_errors: string[]
  confidence: number
  ai_provider?: { name: string; model: string; latency_ms: number } | null
  ai_note?: string
}

export interface VisionAnalyzeResponse {
  observation_id: number | null
  timestamp: string
  screen: { width: number; height: number }
  active_window: ActiveWindowInfo | null
  visible_windows: ActiveWindowInfo[]
  elements: VisionElement[]
  browser: BrowserState
  analysis: VisionAnalysisResult
  screenshot: ScreenshotData | null
}

export interface TaskAction {
  id: number
  task_id: number
  position: number
  type: string
  params: Record<string, unknown>
  description: string
  valid: boolean
  validation_error: string | null
  risk: 'normal' | 'destructive' | string
  status: 'pending' | 'running' | 'completed' | 'failed' | 'stopped' | 'cancelled' | 'invalid' | string
  result: string | null
  error: string | null
  started_at: string | null
  finished_at: string | null
}

export type TaskStatus =
  | 'pending_approval'
  | 'invalid'
  | 'approved'
  | 'running'
  | 'completed'
  | 'failed'
  | 'rejected'
  | 'stopped'

export interface TaskItem {
  id: number
  conversation_id: number | null
  instruction: string
  summary: string
  status: TaskStatus
  requires_confirmation: boolean
  error: string | null
  provider: string | null
  created_at: string
  updated_at: string
  actions: TaskAction[]
}

export type AgentStatus =
  | 'PENDING'
  | 'PLANNING'
  | 'WAITING_APPROVAL'
  | 'EXECUTING'
  | 'VERIFYING'
  | 'COMPLETED'
  | 'FAILED'
  | 'CANCELLED'

export interface AgentTaskStep {
  id: number
  task_id: number
  step_index: number
  action_type: string
  params: Record<string, unknown>
  params_hash: string
  description: string
  expected_result: string
  validation_condition: string
  risk_level: 1 | 2 | 3
  risk_label: string
  risk_reason: string | null
  consequence: string
  valid: boolean
  validation_error: string | null
  approved: boolean
  status: AgentStatus
  retry_count: number
  max_retries: number
  result: string | null
  error: string | null
  recovery_note: string | null
  started_at: string | null
  finished_at: string | null
}

export interface ExecutionLog {
  id: number
  task_id: number
  step_id: number | null
  level: 'info' | 'warn' | 'error' | 'recovery' | 'approval' | string
  phase: 'OBSERVE' | 'PLAN' | 'APPROVAL' | 'ACT' | 'VERIFY' | 'RECOVER' | 'SYSTEM' | string
  message: string
  details: string | null
  created_at: string
}

export interface ObservationSummary {
  id: number
  task_id: number | null
  step_id: number | null
  source: string
  active_app: string | null
  window_title: string | null
  screen_width: number | null
  screen_height: number | null
  elements: VisionElement[]
  summary: string
  created_at: string
}

export interface AgentTask {
  id: number
  conversation_id: number | null
  instruction: string
  goal: string
  summary: string
  status: AgentStatus
  requires_confirmation: boolean
  approval_level: 1 | 2 | 3
  current_step_index: number
  total_steps: number
  progress_percent: number
  current_app: string | null
  paused: boolean
  result_summary: string | null
  error: string | null
  provider: string | null
  created_at: string
  updated_at: string
  steps: AgentTaskStep[]
  logs: ExecutionLog[]
  observations: ObservationSummary[]
}

export interface RecoveryNotice {
  task_id: number
  step_id: number
  attempt: number
  max_retries: number
  note: string
}

export interface MessageItem {
  id: number
  conversation_id: number
  role: 'user' | 'assistant' | 'system'
  content: string
  provider: string | null
  model: string | null
  task_id: number | null
  created_at: string
}

export interface ConversationSummary {
  id: number
  title: string
  created_at: string
  updated_at: string
  message_count: number
}

export interface HistoryResponse {
  conversations: ConversationSummary[]
  conversation_id: number | null
  messages: MessageItem[]
}

export interface ChatResponse {
  conversation_id: number
  user_message: MessageItem
  assistant_message: MessageItem
  task: TaskItem | null
  autonomous_task?: AgentTask | null
  research_task?: ResearchTask | null
  development_task?: DevTask | null
  automation_task?: AutomationTask | null
  provider: {
    name: string
    model: string
    latency_ms: number
    fallback_used: boolean
    errors: string[]
    structured: boolean
  }
  screenshot_attached: boolean
}

export interface FlynnSettings {
  provider_mode: ProviderMode
  openai_model: string
  ollama_model: string
  temperature: number
  history_context_messages: number
  tts_enabled: boolean
  tts_voice: string
  tts_rate: number
  tts_pitch: number
  voice_language: string
  voice_auto_send: boolean
  screenshot_auto_refresh: number
  attach_screenshot: boolean
  agent_max_steps: number
  agent_max_retries: number
  browser_headless: boolean
  browser_allowed_domains: string[]
  browser_persistent_profile?: boolean
  search_provider?: 'auto' | 'tavily' | 'brave' | 'serper' | 'searxng' | 'open_public' | string
  clipboard_enabled?: boolean
  personality_mode?: 'normal' | 'concise' | 'detailed' | 'developer' | 'professional' | 'voice_conversation'
  interaction_mode?: 'text_only' | 'voice_only' | 'combined'
  response_length?: 'short' | 'balanced' | 'detailed'
  assistant_greeting?: string
  voice_mode?: 'push_to_talk' | 'hands_free'
  wake_word_enabled?: boolean
  wake_word?: string
  voice_input_device?: string
  voice_output_device?: string
  vad_sensitivity?: number
  noise_suppression?: boolean
  context_enabled?: boolean
  context_ttl_minutes?: number
  context_share_active_app?: boolean
  context_share_browser?: boolean
  context_share_project?: boolean
  memory_auto_extract?: boolean
  memory_semantic_enabled?: boolean
  cloud_upload_disclosure_required?: boolean
  proactive_enabled?: boolean
}

export interface FlynnPreferences {
  user_name: string
  custom_instructions: string
  default_save_dir: 'Desktop' | 'Documents' | 'Downloads'
}

export interface SettingsResponse {
  settings: FlynnSettings
  preferences: FlynnPreferences
  environment: {
    openai_configured: boolean
    openai_base_url: string
    ollama_host: string
    default_openai_model: string
    default_ollama_model: string
    server_transcription: boolean
    max_type_chars: number
    agent_max_steps?: number
    agent_max_retries?: number
    search_providers?: SearchProviderInfo[]
    download_dir?: string
    report_dir?: string
    browser_profile_dir?: string
  }
  action_types: Record<string, string>
  agent_action_types?: Record<string, string>
  apps: AppItem[]
}

export interface AuditEntry {
  id: number
  ts: string
  event: string
  details: string
}

// ============================================================ Stage 4 Developer
export interface ToolchainTool {
  id: string
  label: string
  installed: boolean
  path: string | null
  version: string | null
}

export interface ToolchainInfo {
  tools: Record<string, ToolchainTool>
  installed_count: number
  total_count: number
  projects_root: string
}

export interface DevProject {
  id: number
  name: string
  path: string
  language: string
  framework: string
  description: string
  git_branch: string | null
  git_remote: string | null
  status: string
  last_activity: string
  created_at: string
  updated_at: string
  exists?: boolean
}

export interface ProjectTreeNode {
  name: string
  path: string
  type: 'directory' | 'file'
  language?: string
  size_bytes?: number
  restricted?: boolean
  children?: ProjectTreeNode[]
}

export interface ProjectFileData {
  rel_path: string
  language: string
  content: string
  total_lines: number
  size_bytes: number
  sha256: string
  truncated: boolean
}

export interface CodeChangeItem {
  id: number
  project_id: number
  task_id: number | null
  rel_path: string
  change_type: string
  diff_text: string
  status: string
  approved: boolean
  created_at: string
}

export interface DevTaskStep {
  index: number
  title: string
  detail: string
  status: string
}

export interface DevTaskReport {
  project_id?: number
  project_name?: string
  project_path?: string
  files_created?: string[]
  files_modified?: string[]
  dependencies_installed?: string[]
  commands_executed?: Array<{ command: string; status: string; exit_code: number | null; duration_ms: number }>
  tests_performed?: Array<{ framework: string; status: string; summary: string }>
  remaining_issues?: string[]
  run_instructions?: string[]
}

export interface DevTask {
  id: number
  project_id: number | null
  conversation_id: number | null
  objective: string
  task_type: string
  status: string
  plan: {
    project_name?: string
    stack?: string
    requirements?: string[]
    questions?: string[]
    architecture?: string
    proposed_files?: Array<{ rel_path: string; change_type: string; summary?: string }>
    proposed_commands?: Array<{ argv: string[]; risk_level: number; reason: string }>
  }
  proposed_changes: Array<{ rel_path: string; change_type: string; summary: string }>
  steps: DevTaskStep[]
  questions: string[]
  report: DevTaskReport
  requires_approval: boolean
  approved: boolean
  error: string | null
  created_at: string
  updated_at: string
}

export interface DevCommandRecord {
  id: number
  project_id: number
  task_id: number | null
  command_id: string
  argv: string[]
  command_display: string
  cwd: string
  risk_level: number
  approved: boolean
  status: string
  exit_code: number | null
  stdout: string
  stderr: string
  duration_ms: number
  created_at: string
  finished_at: string | null
}

export interface TestRunItem {
  id: number
  project_id: number
  framework: string
  command: string
  status: string
  passed_count: number
  failed_count: number
  skipped_count: number
  duration_ms: number
  output: string
  summary: string
  created_at: string
}

export interface TestRunResponse {
  project_id: number
  scope: string
  detected_frameworks: string[]
  overall_status: string
  passed_count: number
  failed_count: number
  skipped_count: number
  results: TestRunItem[]
}

export interface CodeReviewFinding {
  file: string
  line: number
  severity: 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW' | 'INFORMATIONAL'
  problem: string
  impact: string
  suggestion: string
  confidence: number
}

export interface CodeReviewResult {
  project_id: number
  files_reviewed: string[]
  summary: string
  counts: Record<string, number>
  findings: CodeReviewFinding[]
}

export interface DebugSession {
  id: number
  project_id: number
  error_summary: string
  exception_type: string
  root_cause: string
  affected_files: string[]
  proposed_fix: {
    fix_summary?: string
    rel_path?: string
    target?: string
    replacement?: string
    diff_text?: string
    confidence?: number
  }
  attempt_count: number
  status: string
  created_at: string
  updated_at: string
}

export interface GitStatusResponse {
  is_repo: boolean
  branch: string | null
  dirty: boolean
  staged: string[]
  modified: string[]
  untracked: string[]
  remotes: Record<string, string>
  recent_commits: Array<{ hash: string; short_hash: string; author: string; date: string; message: string }>
  branches?: Array<{ name: string; current: boolean }>
}

export interface GitDiffResponse {
  is_repo: boolean
  staged: boolean
  rel_path: string | null
  diff: string
  files_changed: number
}

export interface ProjectMemoryResponse {
  project_id: number
  architecture: {
    summary: string
    languages: string[]
    frameworks: string[]
    entry_points: string[]
    config_files: string[]
    folder_structure: string[]
    conventions: string[]
    decisions: string[]
  } | null
  preferences: Record<string, unknown>
}

// ============================================================ Stage 5 Automation
export interface AutomationApproval {
  id: number
  request_uid: string
  action_type: string
  params: Record<string, unknown>
  params_hash: string
  risk_level: 'LOW' | 'MODERATE' | 'HIGH'
  consequence: string
  preview: Record<string, unknown>
  status: string
}

export interface AutomationStep {
  index: number
  action_type: string
  params: Record<string, unknown>
  description: string
  expected_result?: string
  risk_level: 'LOW' | 'MODERATE' | 'HIGH'
  status: string
  result?: unknown
  error?: string | null
}

export interface AutomationTask {
  id: number
  task_uid: string
  instruction: string
  summary: string
  status: string
  risk_level: 'LOW' | 'MODERATE' | 'HIGH'
  explanation: string
  steps: AutomationStep[]
  approvals: AutomationApproval[]
  current_step_index: number
  total_steps: number
  progress_percent: number
  result_summary: string | null
  error: string | null
  created_at: string
  updated_at: string
}

export interface AutomationLogItem {
  id: number
  task_id: number | null
  execution_id: number | null
  step_index: number | null
  action: string
  level: string
  status: string
  approval_status: string
  message: string
  created_at: string
}

export interface WorkflowItem {
  id: number
  name: string
  description: string
  trigger_type: string
  trigger_config: Record<string, unknown>
  conditions: Array<Record<string, unknown>>
  required_permissions: string[]
  enabled: boolean
  last_run_at: string | null
  run_count: number
  steps: Array<{
    id?: number
    action_type: string
    params: Record<string, unknown>
    description: string
    risk_level?: string
  }>
}

export interface ScheduledTaskItem {
  id: number
  name: string
  description: string
  schedule_type: 'once' | 'daily' | 'weekly' | 'monthly' | 'custom_interval'
  schedule_config: Record<string, unknown>
  timezone: string
  target_type: 'automation' | 'workflow'
  target_id: number | null
  instruction: string
  status: string
  requires_approval: boolean
  next_run_at: string | null
  last_run_at: string | null
  run_count: number
  last_result: string | null
}

export interface AutomationWorkspaceItem {
  id: number
  name: string
  path: string
  kind: string
  read_only: boolean
  approved: boolean
  exists: boolean
  source: string
}

export interface FileSearchResult {
  name: string
  path: string
  rel_path: string
  extension: string
  category: string
  size_bytes: number
  modified_at: string
}

export interface DuplicateGroup {
  sha256: string
  size_bytes: number
  count: number
  files: string[]
}

export interface RunningProcessItem {
  pid: number
  name: string
  ram_mb: number
  cpu_percent: number
  status: string
  critical: boolean
}

export interface InstalledAppItem {
  key: string
  label: string
  installed: boolean
  path: string | null
}

export interface AppProfileItem {
  id: number
  name: string
  key: string
  description: string
  apps: Array<{ app: string; target_path: string | null }>
}

export interface PersonalMemoryItem {
  id: number
  category: string
  key: string
  title: string
  content: string
  metadata: Record<string, unknown>
  source: string
  approved: boolean
  created_at: string
  updated_at: string
}

// ============================================================ Stage 6 Ultimate
export interface VoiceCapabilities {
  stt_engine: string
  tts_engines: string[]
  gemini_transport_mode: string
  supports_live_bidi: boolean
  live_bidi_models: string[]
  tts_models: string[]
  honest_note: string
  vad_config: {
    rms_threshold: number
    silence_ms: number
    noise_suppression: boolean
    echo_cancellation: boolean
    auto_gain_control: boolean
  }
  privacy: {
    explicit_mic_permission_required: boolean
    secret_recording: boolean
    raw_audio_retained: boolean
  }
}

export interface VoiceSessionItem {
  id: number
  session_uid: string
  mode: 'push_to_talk' | 'hands_free'
  transport_mode: string
  status: string
  mic_permission_granted: boolean
  input_device: string
  output_device: string
  wake_word_enabled: boolean
  started_at: string
  stopped_at: string | null
}

export interface VoiceSettingsData {
  voice_mode: 'push_to_talk' | 'hands_free'
  tts_enabled: boolean
  tts_voice: string
  tts_rate: number
  tts_pitch: number
  tts_engine: 'browser' | 'windows_sapi' | 'gemini_tts'
  voice_language: string
  voice_auto_send: boolean
  wake_word_enabled: boolean
  wake_word: string
  voice_input_device: string
  voice_output_device: string
  vad_sensitivity: number
  noise_suppression: boolean
}

export interface CloudDisclosure {
  required: boolean
  destination: string
  model: string
  filename: string
  kind: string
  size_bytes: number
  data_sent: string
  retention: string
}

export interface MultimodalAsset {
  id: number
  asset_uid: string
  kind: 'image' | 'document' | 'audio' | 'video'
  filename: string
  mime_type: string
  size_bytes: number
  disclosed_to_cloud: boolean
  disclosure_note: string
  analysis: Record<string, unknown> | null
  cloud_disclosure: CloudDisclosure
  expires_at: string
  created_at: string
}

export interface ScreenWindowItem {
  hwnd: number
  title: string
  class_name: string
  pid: number
  process?: string
  rect?: { left: number; top: number; right: number; bottom: number; width: number; height: number } | null
  is_active: boolean
  is_dashboard: boolean
}

export interface ScreenIntelCapture {
  capture_id: string
  mode: 'desktop' | 'window' | 'region'
  timestamp: string
  width: number
  height: number
  image: string
  mime: string
}

export interface ScreenIntelAnalysis {
  capture_id: string
  mode: string
  timestamp: string
  width: number
  height: number
  image: string
  mime: string
  elements: VisionElement[]
  ocr: { text: string; uia_text: string; engine: string }
  analysis: {
    summary: string
    layout: string
    errors_found: string[]
    suggested_actions: Array<{ label: string; reason: string; target?: string; grounding?: Record<string, unknown> }>
    confidence: number
    engine: string
  }
}

export interface SpecializedAgent {
  agent_id: string
  name: string
  role: string
  description: string
  scope: string
  allowed_tools: string[]
  enabled: boolean
  max_depth: number
  max_tool_calls: number
  timeout_s: number
}

export interface TaskEvaluationItem {
  id: number
  execution_id: number | null
  task_ref: string
  completed: boolean
  tool_succeeded: boolean
  has_evidence: boolean
  failure_class: string
  retry_safe: boolean
  needs_user_input: boolean
  confidence: number
  uncertainty_note: string
  evidence: Array<Record<string, unknown>>
  recovery_plan: { action?: string; retry_safe?: boolean; steps?: string[] }
  created_at: string
}

export interface AgentExecutionItem {
  id: number
  exec_uid: string
  parent_exec_id: number | null
  agent_id: string
  goal: string
  status: string
  depth: number
  tool_calls_used: number
  steps: Array<Record<string, unknown>>
  result_summary: string
  requires_approval: boolean
  approved: boolean
  error: string | null
  evaluation?: TaskEvaluationItem
  started_at: string
  finished_at: string | null
}

export interface AgentDelegationItem {
  id: number
  parent_exec_id: number
  child_exec_id: number | null
  from_agent: string
  to_agent: string
  reason: string
  status: string
  created_at: string
}

export interface LongTermMemoryEntry {
  id: number
  entry_uid: string
  category: string
  title: string
  content: string
  tags: string[]
  importance: number
  source: string
  approved: boolean
  requires_approval: boolean
  conflict_of_id: number | null
  expires_at: string | null
  access_count: number
  score?: number
  created_at: string
  updated_at: string
}

export interface NotificationItem {
  id: number
  notif_uid: string
  source: string
  category: string
  priority: 'low' | 'normal' | 'high' | 'critical'
  title: string
  message: string
  read: boolean
  dismissed: boolean
  suppressed_quiet: boolean
  created_at: string
}

export interface NotificationSettingsData {
  enabled: boolean
  quiet_hours_enabled: boolean
  quiet_start: string
  quiet_end: string
  timezone: string
  min_priority: 'low' | 'normal' | 'high' | 'critical'
  sources: Record<string, boolean>
  watched_apps: string[]
  watched_folders: string[]
  long_process_threshold_s: number
  rules: Array<{ id: string; name: string; source: string; priority: string; enabled: boolean; message_contains: string }>
}

export interface SystemResourcesDetail {
  hardware: Record<string, unknown> & {
    cpu_physical_cores?: number
    cpu_logical_cores?: number
    cpu_percent?: number
    ram_total_gb?: number
    ram_used_gb?: number
    ram_percent?: number
    gpu?: GpuInfo | null
    ffmpeg_available?: boolean
    tesseract_available?: boolean
  }
  gemini: {
    capabilities: Record<string, unknown> & {
      model?: string
      api_version?: string
      transport_mode?: string
      supports_streaming?: boolean
      supports_live_bidi?: boolean
      input_token_limit?: number
      output_token_limit?: number
      live_bidi_models?: string[]
      tts_models?: string[]
      embed_models?: string[]
    }
    usage: {
      calls: number
      ok_calls: number
      prompt_tokens: number
      output_tokens: number
      total_tokens: number
      avg_latency_ms: number
      recent: Array<Record<string, unknown>>
    }
  }
  last_cleanup: Record<string, unknown> | null
  personality_modes: Record<string, { label: string; style: string }>
  interaction_modes: Record<string, string>
}
