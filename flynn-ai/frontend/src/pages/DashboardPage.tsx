import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AlertCircle, BookOpen, Brain, Code2, Cpu, Globe, Sparkles, X } from 'lucide-react'
import { ActionCenter } from '../components/ActionCenter'
import { ApprovalDialog } from '../components/ApprovalDialog'
import { AutomationWorkspace } from '../components/AutomationWorkspace'
import { AutonomousTaskCenter } from '../components/AutonomousTaskCenter'
import { BrowserControlPanel } from '../components/BrowserControlPanel'
import { ChatCenter } from '../components/ChatCenter'
import { ComparisonWorkspace } from '../components/ComparisonWorkspace'
import { DesktopMonitor } from '../components/DesktopMonitor'
import { DeveloperWorkspace } from '../components/DeveloperWorkspace'
import { Header } from '../components/Header'
import { HistoryDrawer } from '../components/HistoryDrawer'
import { IntelligenceWorkspace, type IntelligenceSubTab } from '../components/IntelligenceWorkspace'
import { ResearchCenter } from '../components/ResearchCenter'
import { SettingsModal } from '../components/SettingsModal'
import { SystemMonitor } from '../components/SystemMonitor'
import { useAgentSocket } from '../hooks/useAgentSocket'
import { useVoice } from '../hooks/useVoice'
import { api } from '../services/api'
import type {
  AgentDelegationItem,
  AgentExecutionItem,
  AgentTask,
  AppProfileItem,
  AutomationLogItem,
  AutomationTask,
  AutomationWorkspaceItem,
  BrowserDownloadItem,
  BrowserPageIntelligence,
  BrowserState,
  BrowserTab,
  CodeChangeItem,
  CodeReviewResult,
  ComparisonResult,
  ConversationSummary,
  DebugSession,
  DevCommandRecord,
  DevProject,
  DevTask,
  DuplicateGroup,
  FileSearchResult,
  FlynnSettings,
  GitDiffResponse,
  GitStatusResponse,
  InstalledAppItem,
  LongTermMemoryEntry,
  MessageItem,
  MultimodalAsset,
  NotificationItem,
  NotificationSettingsData,
  PersonalMemoryItem,
  ProjectFileData,
  ProjectTreeNode,
  ProviderMode,
  RecoveryNotice,
  ResearchReportMeta,
  ResearchTask,
  RunningProcessItem,
  ScheduledTaskItem,
  ScreenIntelAnalysis,
  ScreenIntelCapture,
  ScreenWindowItem,
  ScreenshotData,
  SettingsResponse,
  SpecializedAgent,
  SystemResourcesDetail,
  SystemStatusResponse,
  TaskItem,
  TestRunItem,
  ToolchainInfo,
  VisionAnalyzeResponse,
  VisionElement,
  VoiceCapabilities,
  VoiceSessionItem,
  VoiceSettingsData,
  WorkflowItem,
} from '../types/flynn'

const FALLBACK_SETTINGS: FlynnSettings = {
  provider_mode: 'hybrid',
  openai_model: 'gpt-4o-mini',
  ollama_model: 'llama3.2',
  temperature: 0.4,
  history_context_messages: 20,
  tts_enabled: true,
  tts_voice: '',
  tts_rate: 1.0,
  tts_pitch: 1.0,
  voice_language: 'en-US',
  voice_auto_send: true,
  screenshot_auto_refresh: 0,
  attach_screenshot: false,
  agent_max_steps: 20,
  agent_max_retries: 2,
  browser_headless: false,
  browser_allowed_domains: [],
  browser_persistent_profile: false,
  search_provider: 'auto',
}

type WorkspaceTab = 'agent' | 'browser' | 'research' | 'developer' | 'automation' | 'intelligence'

export function DashboardPage() {
  const [online, setOnline] = useState(true)
  const [workspaceTab, setWorkspaceTab] = useState<WorkspaceTab>('agent')
  const [system, setSystem] = useState<SystemStatusResponse | null>(null)
  const [settingsData, setSettingsData] = useState<SettingsResponse | null>(null)
  const [conversations, setConversations] = useState<ConversationSummary[]>([])
  const [conversationId, setConversationId] = useState<number | null>(null)
  const [messages, setMessages] = useState<MessageItem[]>([])
  const [tasks, setTasks] = useState<TaskItem[]>([])
  const [agentTasks, setAgentTasks] = useState<AgentTask[]>([])
  const [selectedAgentTaskId, setSelectedAgentTaskId] = useState<number | null>(null)
  const [approvalDialogTask, setApprovalDialogTask] = useState<AgentTask | null>(null)
  const [recoveryNotice, setRecoveryNotice] = useState<RecoveryNotice | null>(null)

  // Stage 2 Vision
  const [screenshot, setScreenshot] = useState<ScreenshotData | null>(null)
  const [visionData, setVisionData] = useState<VisionAnalyzeResponse | null>(null)
  const [visionElements, setVisionElements] = useState<VisionElement[]>([])
  const [shotLoading, setShotLoading] = useState(false)
  const [analyzingVision, setAnalyzingVision] = useState(false)
  const [shotError, setShotError] = useState<string | null>(null)

  // Stage 3 Browser Control
  const [browserState, setBrowserState] = useState<BrowserState | null>(null)
  const [browserTabs, setBrowserTabs] = useState<BrowserTab[]>([])
  const [pageIntel, setPageIntel] = useState<BrowserPageIntelligence | null>(null)
  const [browserShot, setBrowserShot] = useState<{
    image: string
    mime: string
    url: string
    title: string
    timestamp: string
  } | null>(null)
  const [downloads, setDownloads] = useState<BrowserDownloadItem[]>([])
  const [browserBusy, setBrowserBusy] = useState(false)
  const [browserError, setBrowserError] = useState<string | null>(null)

  // Stage 3 Web Research & Comparison
  const [researchTasks, setResearchTasks] = useState<ResearchTask[]>([])
  const [selectedResearchId, setSelectedResearchId] = useState<number | null>(null)
  const [researchReports, setResearchReports] = useState<ResearchReportMeta[]>([])
  const [startingResearch, setStartingResearch] = useState(false)
  const [exportingReport, setExportingReport] = useState(false)

  // Stage 4 Developer Workspace
  const [devProjects, setDevProjects] = useState<DevProject[]>([])
  const [selectedProjectId, setSelectedProjectId] = useState<number | null>(null)
  const [toolchain, setToolchain] = useState<ToolchainInfo | null>(null)
  const [devTree, setDevTree] = useState<ProjectTreeNode[]>([])
  const [devChanges, setDevChanges] = useState<CodeChangeItem[]>([])
  const [devActiveFile, setDevActiveFile] = useState<ProjectFileData | null>(null)
  const [devSearchResults, setDevSearchResults] = useState<Array<{ rel_path: string; line: number; preview: string }>>([])
  const [devArchSummary, setDevArchSummary] = useState<string | null>(null)
  const [devTasks, setDevTasks] = useState<DevTask[]>([])
  const [devCommands, setDevCommands] = useState<DevCommandRecord[]>([])
  const [devLiveOutput, setDevLiveOutput] = useState<Record<string, string>>({})
  const [pendingCmdApproval, setPendingCmdApproval] = useState<{ command: string; message: string; riskLevel: number } | null>(null)
  const [devTestFrameworks, setDevTestFrameworks] = useState<string[]>([])
  const [devTestResults, setDevTestResults] = useState<TestRunItem[]>([])
  const [devReviewResult, setDevReviewResult] = useState<CodeReviewResult | null>(null)
  const [devDebugSessions, setDevDebugSessions] = useState<DebugSession[]>([])
  const [devGitStatus, setDevGitStatus] = useState<GitStatusResponse | null>(null)
  const [devGitDiff, setDevGitDiff] = useState<GitDiffResponse | null>(null)
  const [devBusy, setDevBusy] = useState(false)
  const [developerMode, setDeveloperMode] = useState(false)

  // Stage 5 Automation & Productivity
  const [automationMode, setAutomationMode] = useState(false)
  const [autoTasks, setAutoTasks] = useState<AutomationTask[]>([])
  const [autoLogs, setAutoLogs] = useState<AutomationLogItem[]>([])
  const [workflows, setWorkflows] = useState<WorkflowItem[]>([])
  const [schedules, setSchedules] = useState<ScheduledTaskItem[]>([])
  const [autoWorkspaces, setAutoWorkspaces] = useState<AutomationWorkspaceItem[]>([])
  const [fileResults, setFileResults] = useState<FileSearchResult[]>([])
  const [duplicates, setDuplicates] = useState<DuplicateGroup[]>([])
  const [orgPreview, setOrgPreview] = useState<Array<{ src: string; dst: string; category: string; collision: boolean }> | null>(null)
  const [processes, setProcesses] = useState<RunningProcessItem[]>([])
  const [installedApps, setInstalledApps] = useState<InstalledAppItem[]>([])
  const [appProfiles, setAppProfiles] = useState<AppProfileItem[]>([])
  const [memItems, setMemItems] = useState<PersonalMemoryItem[]>([])
  const [memCategories, setMemCategories] = useState<string[]>([])
  const [clipEnabled, setClipEnabled] = useState(false)
  const [clipResult, setClipResult] = useState<string | null>(null)
  const [autoBusy, setAutoBusy] = useState(false)

  // Stage 6 Ultimate Intelligence
  const [intelSubTab, setIntelSubTab] = useState<IntelligenceSubTab>('voice')
  const [intelBusy, setIntelBusy] = useState(false)
  const [voiceCaps, setVoiceCaps] = useState<VoiceCapabilities | null>(null)
  const [voiceSession, setVoiceSession] = useState<VoiceSessionItem | null>(null)
  const [voiceCfg, setVoiceCfg] = useState<VoiceSettingsData | null>(null)
  const [mmAssets, setMmAssets] = useState<MultimodalAsset[]>([])
  const [screenSharing, setScreenSharing] = useState(false)
  const [screenWins, setScreenWins] = useState<ScreenWindowItem[]>([])
  const [screenCap, setScreenCap] = useState<ScreenIntelCapture | null>(null)
  const [screenAnalysis, setScreenAnalysis] = useState<ScreenIntelAnalysis | null>(null)
  const [specAgents, setSpecAgents] = useState<SpecializedAgent[]>([])
  const [agentExecs, setAgentExecs] = useState<AgentExecutionItem[]>([])
  const [agentDelegs, setAgentDelegs] = useState<AgentDelegationItem[]>([])
  const [ltMemory, setLtMemory] = useState<LongTermMemoryEntry[]>([])
  const [ltCategories, setLtCategories] = useState<string[]>([])
  const [notifications, setNotifications] = useState<NotificationItem[]>([])
  const [notifUnread, setNotifUnread] = useState(0)
  const [notifSettings, setNotifSettings] = useState<NotificationSettingsData | null>(null)
  const [sysResDetail, setSysResDetail] = useState<SystemResourcesDetail | null>(null)
  const [orchestrateMode, setOrchestrateMode] = useState(false)
  const [streamMode, setStreamMode] = useState(false)
  const [streamingText, setStreamingText] = useState('')
  const [activeToolStatus, setActiveToolStatus] = useState<string | null>(null)

  // Composer & UI modals
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [planningAgent, setPlanningAgent] = useState(false)
  const [agentBusy, setAgentBusy] = useState(false)
  const [attachShotOnce, setAttachShotOnce] = useState(false)
  const [autonomousMode, setAutonomousMode] = useState(false)
  const [researchMode, setResearchMode] = useState(false)
  const [busyTaskId, setBusyTaskId] = useState<number | null>(null)
  const [verifyingAi, setVerifyingAi] = useState(false)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [banner, setBanner] = useState<{ kind: 'error' | 'info'; text: string } | null>(null)

  const settings = settingsData?.settings ?? FALLBACK_SETTINGS
  const attachScreenshot = attachShotOnce || settings.attach_screenshot
  const prevBusyRef = useRef(false)
  const conversationIdRef = useRef(conversationId)
  conversationIdRef.current = conversationId

  const upsertAgentTask = useCallback((task: AgentTask) => {
    setAgentTasks((prev) => {
      const idx = prev.findIndex((t) => t.id === task.id)
      if (idx === -1) return [task, ...prev]
      const next = [...prev]
      next[idx] = task
      return next
    })
  }, [])

  const upsertResearchTask = useCallback((task: ResearchTask) => {
    setResearchTasks((prev) => {
      const idx = prev.findIndex((t) => t.id === task.id)
      if (idx === -1) return [task, ...prev]
      const next = [...prev]
      next[idx] = task
      return next
    })
  }, [])

  const upsertDevTask = useCallback((task: DevTask) => {
    setDevTasks((prev) => {
      const idx = prev.findIndex((t) => t.id === task.id)
      if (idx === -1) return [task, ...prev]
      const next = [...prev]
      next[idx] = task
      return next
    })
  }, [])

  const upsertAutoTask = useCallback((task: AutomationTask) => {
    setAutoTasks((prev) => {
      const idx = prev.findIndex((t) => t.id === task.id)
      if (idx === -1) return [task, ...prev]
      const next = [...prev]
      next[idx] = task
      return next
    })
  }, [])

  const refreshAutomation = useCallback(async () => {
    try {
      const [tRes, lRes, wRes, sRes, wsRes, procRes, instRes, profRes, mRes, cRes] = await Promise.all([
        api.autoTasks(),
        api.autoLogs(),
        api.workflows(),
        api.schedulerTasks(),
        api.fileWorkspaces(),
        api.runningApps('ram'),
        api.installedApps(),
        api.appProfiles(),
        api.personalMemory(),
        api.clipboardStatus(),
      ])
      setAutoTasks(tRes.tasks)
      setAutoLogs(lRes.logs)
      setWorkflows(wRes.workflows)
      setSchedules(sRes.tasks)
      setAutoWorkspaces(wsRes.workspaces)
      setProcesses(procRes.processes)
      setInstalledApps(instRes.approved_apps)
      setAppProfiles(profRes.profiles)
      setMemItems(mRes.items)
      setMemCategories(mRes.categories)
      setClipEnabled(cRes.enabled)
    } catch {
      // ignore offline race
    }
  }, [])

  const refreshIntelligence = useCallback(async () => {
    try {
      const [vc, vs, vset, mm, sc, sw, ag, ax, ad, lm, nt, nset, sr] = await Promise.all([
        api.voiceCapabilities(),
        api.voiceSessionStatus(),
        api.voiceSettings(),
        api.multimodalAssets(),
        api.screenStatus(),
        api.screenWindows(),
        api.agentsList(),
        api.agentExecutions(),
        api.agentDelegations(),
        api.ltMemoryList(),
        api.notifications(),
        api.notificationSettings(),
        api.systemResources(),
      ])
      setVoiceCaps(vc)
      setVoiceSession(vs.session)
      setVoiceCfg(vset.settings)
      setMmAssets(mm.assets)
      setScreenSharing(sc.sharing_active)
      setScreenWins(sw.windows)
      setSpecAgents(ag.agents)
      setAgentExecs(ax.executions)
      setAgentDelegs(ad.delegations)
      setLtMemory(lm.items)
      setLtCategories(lm.categories)
      setNotifications(nt.notifications)
      setNotifUnread(nt.unread_count)
      setNotifSettings(nset.settings)
      setSysResDetail(sr)
    } catch {
      // ignore offline race
    }
  }, [])

  const refreshDevWorkspace = useCallback(async (projId?: number | null) => {
    try {
      const [projRes, tcRes, tRes] = await Promise.all([
        api.devProjects(),
        api.devToolchain(false),
        api.devTasks(),
      ])
      setDevProjects(projRes.projects)
      setToolchain(tcRes)
      setDevTasks(tRes.tasks)
      const targetId = projId !== undefined ? projId : projRes.projects[0]?.id ?? null
      setSelectedProjectId((cur) => (projId !== undefined ? projId : cur ?? targetId))
      if (targetId) {
        const [detail, files, cmds, tests, dbg, git] = await Promise.all([
          api.devProjectDetail(targetId),
          api.devProjectFiles(targetId),
          api.devCommandHistory(targetId),
          api.devTestHistory(targetId),
          api.devDebugHistory(targetId),
          api.devGitStatus(targetId),
        ])
        setDevArchSummary(detail.architecture?.summary ?? null)
        setDevTestFrameworks(detail.test_frameworks || [])
        setDevTree(files.tree || [])
        setDevChanges(files.recent_changes || detail.recent_changes || [])
        setDevCommands(cmds.commands || [])
        setDevTestResults(tests.results || [])
        setDevDebugSessions(dbg.sessions || [])
        setDevGitStatus(git)
      }
    } catch {
      // ignore initial offline race
    }
  }, [])

  const refreshHistory = useCallback(async (cid?: number | null) => {
    const target = cid === undefined ? conversationIdRef.current : cid
    const hist = await api.getHistory(target)
    setConversations(hist.conversations)
    setConversationId(hist.conversation_id)
    setMessages(hist.messages)
  }, [])

  const refreshTasks = useCallback(async () => {
    const res = await api.getTasks(30)
    setTasks(res.tasks)
    return res
  }, [])

  const refreshAgentTasks = useCallback(async () => {
    const res = await api.getAutonomousTasks(25)
    setAgentTasks(res.tasks)
    return res
  }, [])

  const refreshResearch = useCallback(async () => {
    const [rtRes, repRes] = await Promise.all([api.getResearchTasks(25), api.getResearchReports(30)])
    setResearchTasks(rtRes.tasks)
    setResearchReports(repRes.reports)
  }, [])

  const refreshBrowserState = useCallback(async () => {
    try {
      const [st, dl] = await Promise.all([api.browserStatus(), api.browserDownloads(30)])
      setBrowserState(st)
      setBrowserTabs(st.tabs || [])
      setDownloads(dl.downloads || [])
    } catch {
      // ignore if browser idle
    }
  }, [])

  const refreshScreenshot = useCallback(async () => {
    setShotLoading(true)
    setShotError(null)
    try {
      const vShot = await api.getVisionScreenshot(1600, 78, true)
      if (vShot.screenshot) setScreenshot(vShot.screenshot)
      setVisionElements(vShot.elements || [])
      setVisionData((prev) => (prev ? { ...prev, screenshot: vShot.screenshot, elements: vShot.elements } : null))
    } catch (err) {
      setShotError(err instanceof Error ? err.message : 'Could not capture desktop.')
    } finally {
      setShotLoading(false)
    }
  }, [])

  const handleAnalyzeVision = useCallback(async () => {
    setAnalyzingVision(true)
    setShotError(null)
    try {
      const res = await api.analyzeVision(undefined, true)
      setVisionData(res)
      if (res.screenshot) setScreenshot(res.screenshot)
      setVisionElements(res.elements || [])
    } catch (err) {
      setShotError(err instanceof Error ? err.message : 'Desktop analysis failed.')
    } finally {
      setAnalyzingVision(false)
    }
  }, [])

  const refreshSystem = useCallback(async (force = false) => {
    try {
      const sys = await api.getSystem(force)
      setSystem(sys)
      if (sys.app.browser) setBrowserState(sys.app.browser)
      setOnline(true)
    } catch {
      setOnline(false)
    }
  }, [])

  // Live WebSocket stream for Stage 2 + Stage 3 + Stage 4 progress
  const { connected: wsConnected } = useAgentSocket({
    onTaskEvent: (task) => {
      upsertAgentTask(task)
    },
    onRecoveryNotice: (notice) => {
      setRecoveryNotice(notice)
    },
    onResearchEvent: (rtask) => {
      upsertResearchTask(rtask)
      if (rtask.status === 'COMPLETED') {
        void api.getResearchReports(30).then((r) => setResearchReports(r.reports)).catch(() => {})
      }
    },
    onDevTaskEvent: (dtask) => {
      upsertDevTask(dtask)
      if (dtask.status === 'COMPLETED' && dtask.project_id) {
        void refreshDevWorkspace(dtask.project_id)
      }
    },
    onDevCommandEvent: (cmd) => {
      setDevCommands((prev) => {
        const idx = prev.findIndex((c) => c.command_id === cmd.command_id)
        if (idx === -1) return [cmd, ...prev]
        const next = [...prev]
        next[idx] = cmd
        return next
      })
    },
    onDevCommandOutput: (cid, _stream, chunk) => {
      setDevLiveOutput((prev) => ({ ...prev, [cid]: (prev[cid] || '') + chunk }))
    },
    onAutomationTaskEvent: (at) => {
      upsertAutoTask(at)
      void api.autoLogs().then((r) => setAutoLogs(r.logs)).catch(() => {})
    },
    onWorkflowEvent: (wf) => {
      setWorkflows((prev) => {
        const idx = prev.findIndex((w) => w.id === wf.id)
        if (idx === -1) return [wf, ...prev]
        const next = [...prev]
        next[idx] = wf
        return next
      })
    },
    onSchedulerEvent: (sc) => {
      setSchedules((prev) => {
        const idx = prev.findIndex((s) => s.id === sc.id)
        if (idx === -1) return [sc, ...prev]
        const next = [...prev]
        next[idx] = sc
        return next
      })
    },
    onAgentExecutionEvent: (ex) => {
      setAgentExecs((prev) => {
        const idx = prev.findIndex((e) => e.id === ex.id)
        if (idx === -1) return [ex, ...prev]
        const next = [...prev]
        next[idx] = ex
        return next
      })
    },
    onNotificationEvent: (ntf) => {
      setNotifications((prev) => [ntf, ...prev.filter((n) => n.id !== ntf.id)])
      setNotifUnread((c) => c + 1)
    },
    onObservation: () => {
      void refreshScreenshot()
    },
    onTaskFinished: (task) => {
      upsertAgentTask(task)
      void refreshHistory()
      void refreshScreenshot()
    },
  })

  // Initial load
  useEffect(() => {
    void (async () => {
      try {
        const [sysRes, setRes, histRes, taskRes, agentRes, resRes, repRes] = await Promise.all([
          api.getSystem(true),
          api.getSettings(),
          api.getHistory(),
          api.getTasks(30),
          api.getAutonomousTasks(25),
          api.getResearchTasks(25),
          api.getResearchReports(30),
        ])
        setSystem(sysRes)
        if (sysRes.app.browser) setBrowserState(sysRes.app.browser)
        setSettingsData(setRes)
        setConversations(histRes.conversations)
        setConversationId(histRes.conversation_id)
        setMessages(histRes.messages)
        setTasks(taskRes.tasks)
        setAgentTasks(agentRes.tasks)
        if (agentRes.tasks.length > 0) setSelectedAgentTaskId(agentRes.tasks[0].id)
        setResearchTasks(resRes.tasks)
        if (resRes.tasks.length > 0) setSelectedResearchId(resRes.tasks[0].id)
        setResearchReports(repRes.reports)
        setOnline(true)
      } catch (err) {
        setOnline(false)
        setBanner({
          kind: 'error',
          text: err instanceof Error ? err.message : 'Cannot reach FLYNN backend.',
        })
      }
      void refreshScreenshot()
      void refreshBrowserState()
      void refreshDevWorkspace()
      void refreshAutomation()
      void refreshIntelligence()
    })()
  }, [refreshAutomation, refreshBrowserState, refreshDevWorkspace, refreshIntelligence, refreshScreenshot])

  // Periodic system monitor polling
  useEffect(() => {
    const id = window.setInterval(() => {
      void refreshSystem(false)
    }, 2000)
    return () => window.clearInterval(id)
  }, [refreshSystem])

  // Optional screenshot auto-refresh
  useEffect(() => {
    const sec = settings.screenshot_auto_refresh
    if (!sec || sec <= 0) return
    const id = window.setInterval(() => {
      void refreshScreenshot()
    }, sec * 1000)
    return () => window.clearInterval(id)
  }, [refreshScreenshot, settings.screenshot_auto_refresh])

  // Poll while tasks are active (fallback if WS disconnected)
  const hasRunningTask = useMemo(
    () => tasks.some((t) => t.status === 'running' || t.status === 'approved'),
    [tasks],
  )
  const hasRunningAgentTask = useMemo(
    () => agentTasks.some((t) => ['EXECUTING', 'VERIFYING', 'PLANNING'].includes(t.status)),
    [agentTasks],
  )
  const hasRunningResearch = useMemo(
    () => researchTasks.some((t) => ['PENDING', 'PLANNING', 'SEARCHING', 'COLLECTING', 'ANALYZING'].includes(t.status)),
    [researchTasks],
  )

  useEffect(() => {
    if (!hasRunningTask && ((!hasRunningAgentTask && !hasRunningResearch) || wsConnected)) {
      if (prevBusyRef.current) {
        prevBusyRef.current = false
        void refreshHistory()
        void refreshScreenshot()
      }
      return
    }
    prevBusyRef.current = true
    const id = window.setInterval(() => {
      if (hasRunningTask) void refreshTasks()
      if (hasRunningAgentTask && !wsConnected) void refreshAgentTasks()
      if (hasRunningResearch && !wsConnected) void refreshResearch()
    }, 750)
    return () => window.clearInterval(id)
  }, [
    hasRunningAgentTask,
    hasRunningResearch,
    hasRunningTask,
    refreshAgentTasks,
    refreshHistory,
    refreshResearch,
    refreshScreenshot,
    refreshTasks,
    wsConnected,
  ])

  const sendTextRef = useRef<(text: string) => void>(() => {})

  const voice = useVoice({
    settings,
    serverTranscriptionAvailable: settingsData?.environment.server_transcription ?? false,
    onTranscript: (text, autoSend) => {
      if (autoSend) {
        void sendTextRef.current(text)
      } else {
        setInput((prev) => (prev ? `${prev} ${text}` : text))
      }
    },
  })

  const sendMessage = useCallback(
    async (explicitText?: string) => {
      const text = (explicitText ?? input).trim()
      if (!text || sending) return
      if (!explicitText) setInput('')
      setSending(true)
      setBanner(null)
      setStreamingText('')
      setActiveToolStatus(null)
      voice.stopSpeaking()

      const useStage6Stream =
        (streamMode || orchestrateMode) && !autonomousMode && !researchMode && !developerMode && !automationMode
      if (useStage6Stream) {
        try {
          let finalReply = ''
          let nextCid = conversationIdRef.current
          await api.chatStream(
            {
              message: text,
              conversation_id: conversationIdRef.current,
              orchestrate: orchestrateMode,
              project_id: selectedProjectId,
            },
            (evName, data) => {
              if (evName === 'user' && typeof data.conversation_id === 'number') {
                nextCid = data.conversation_id
                setConversationId(nextCid)
              } else if (evName === 'context') {
                setActiveToolStatus(`Context resolved (${String(data.memories_count ?? 0)} memories)`)
              } else if (evName === 'agent') {
                const ex = data as unknown as AgentExecutionItem
                setAgentExecs((prev) => [ex, ...prev.filter((x) => x.id !== ex.id)])
                setActiveToolStatus(`Agent ${ex.agent_id}: ${ex.status}`)
              } else if (evName === 'chunk' && typeof data.text === 'string') {
                setStreamingText((prev) => prev + data.text)
              } else if (evName === 'evaluation') {
                setActiveToolStatus(`Evaluated (evidence=${String(data.has_evidence ?? false)})`)
              } else if (evName === 'done') {
                finalReply = typeof data.reply === 'string' ? data.reply : ''
                if (typeof data.conversation_id === 'number') nextCid = data.conversation_id
              } else if (evName === 'error') {
                setBanner({ kind: 'error', text: String(data.message || 'Streaming error.') })
              }
            },
          )
          await refreshHistory(nextCid)
          if (finalReply) voice.speak(finalReply)
        } catch (err) {
          setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Streaming failed.' })
          void refreshHistory()
        } finally {
          setStreamingText('')
          setActiveToolStatus(null)
          setSending(false)
        }
        return
      }

      try {
        const res = await api.chat(
          text,
          conversationIdRef.current,
          attachScreenshot,
          autonomousMode ? true : undefined,
          researchMode ? true : undefined,
          developerMode ? true : undefined,
          developerMode ? selectedProjectId : undefined,
          automationMode ? true : undefined,
        )
        setConversationId(res.conversation_id)
        await refreshHistory(res.conversation_id)
        if (res.task) {
          setTasks((prev) => [res.task!, ...prev.filter((t) => t.id !== res.task!.id)])
          setWorkspaceTab('agent')
        }
        if (res.autonomous_task) {
          upsertAgentTask(res.autonomous_task)
          setSelectedAgentTaskId(res.autonomous_task.id)
          setApprovalDialogTask(res.autonomous_task)
          setWorkspaceTab('agent')
        }
        if (res.research_task) {
          upsertResearchTask(res.research_task)
          setSelectedResearchId(res.research_task.id)
          setWorkspaceTab('research')
        }
        if (res.development_task) {
          upsertDevTask(res.development_task)
          setWorkspaceTab('developer')
        }
        if (res.automation_task) {
          upsertAutoTask(res.automation_task)
          setWorkspaceTab('automation')
        }
        if (res.provider.fallback_used) {
          setBanner({
            kind: 'info',
            text: `Cloud provider failed — automatically switched to local Ollama (${res.provider.model}).`,
          })
        }
        if (res.screenshot_attached) {
          setAttachShotOnce(false)
          void refreshScreenshot()
        }
        voice.speak(res.assistant_message.content)
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Chat request failed.'
        setBanner({ kind: 'error', text: msg })
        void refreshHistory()
      } finally {
        setSending(false)
      }
    },
    [
      attachScreenshot,
      autonomousMode,
      input,
      refreshHistory,
      refreshScreenshot,
      researchMode,
      developerMode,
      automationMode,
      orchestrateMode,
      streamMode,
      selectedProjectId,
      sending,
      upsertAgentTask,
      upsertAutoTask,
      upsertDevTask,
      upsertResearchTask,
      voice,
    ],
  )

  sendTextRef.current = (t: string) => {
    void sendMessage(t)
  }

  // Stage 3 Browser Handlers
  const handleBrowserLaunch = async (persistent: boolean) => {
    setBrowserBusy(true)
    setBrowserError(null)
    try {
      await api.browserLaunch(undefined, persistent)
      await refreshBrowserState()
    } catch (err) {
      setBrowserError(err instanceof Error ? err.message : 'Failed to launch browser.')
    } finally {
      setBrowserBusy(false)
    }
  }

  const handleBrowserClose = async () => {
    setBrowserBusy(true)
    setBrowserError(null)
    try {
      await api.browserClose()
      setBrowserShot(null)
      setPageIntel(null)
      await refreshBrowserState()
    } catch (err) {
      setBrowserError(err instanceof Error ? err.message : 'Failed to close browser.')
    } finally {
      setBrowserBusy(false)
    }
  }

  const handleBrowserNavigate = async (url: string, persistent: boolean) => {
    setBrowserBusy(true)
    setBrowserError(null)
    try {
      const res = await api.browserNavigate(url, persistent)
      if (res.challenge) {
        setBanner({ kind: 'info', text: res.challenge.message })
      }
      await refreshBrowserState()
      const shot = await api.browserScreenshot().catch(() => null)
      if (shot) setBrowserShot(shot)
    } catch (err) {
      setBrowserError(err instanceof Error ? err.message : 'Navigation failed.')
    } finally {
      setBrowserBusy(false)
    }
  }

  const handleBrowserInteract = async (
    action: 'back' | 'forward' | 'refresh' | 'scroll' | 'screenshot' | 'click' | 'fill',
    opts?: { selector?: string; value?: string; direction?: 'up' | 'down'; approved?: boolean },
  ) => {
    setBrowserBusy(true)
    setBrowserError(null)
    try {
      const res = await api.browserInteract({ action, ...opts })
      if (action === 'screenshot') {
        setBrowserShot(res as typeof browserShot)
      } else {
        await refreshBrowserState()
        const shot = await api.browserScreenshot().catch(() => null)
        if (shot) setBrowserShot(shot)
      }
    } catch (err) {
      setBrowserError(err instanceof Error ? err.message : 'Browser action failed.')
    } finally {
      setBrowserBusy(false)
    }
  }

  const handleBrowserNewTab = async (url?: string) => {
    setBrowserBusy(true)
    setBrowserError(null)
    try {
      await api.browserNewTab(url)
      await refreshBrowserState()
      const shot = await api.browserScreenshot().catch(() => null)
      if (shot) setBrowserShot(shot)
    } catch (err) {
      setBrowserError(err instanceof Error ? err.message : 'Could not open tab.')
    } finally {
      setBrowserBusy(false)
    }
  }

  const handleBrowserSwitchTab = async (index: number) => {
    setBrowserBusy(true)
    setBrowserError(null)
    try {
      await api.browserSwitchTab(index)
      await refreshBrowserState()
      const shot = await api.browserScreenshot().catch(() => null)
      if (shot) setBrowserShot(shot)
    } catch (err) {
      setBrowserError(err instanceof Error ? err.message : 'Could not switch tab.')
    } finally {
      setBrowserBusy(false)
    }
  }

  const handleBrowserCloseTab = async (index: number) => {
    setBrowserBusy(true)
    setBrowserError(null)
    try {
      await api.browserCloseTab(index)
      await refreshBrowserState()
    } catch (err) {
      setBrowserError(err instanceof Error ? err.message : 'Could not close tab.')
    } finally {
      setBrowserBusy(false)
    }
  }

  const handleBrowserReadPage = async () => {
    setBrowserBusy(true)
    setBrowserError(null)
    try {
      const intel = await api.browserPage()
      setPageIntel(intel)
    } catch (err) {
      setBrowserError(err instanceof Error ? err.message : 'Could not read page intelligence.')
    } finally {
      setBrowserBusy(false)
    }
  }

  const handleBrowserDownload = async (url: string, confirmExecutable = false) => {
    setBrowserBusy(true)
    setBrowserError(null)
    try {
      const dl = await api.browserDownload(url, confirmExecutable)
      setBanner({
        kind: 'info',
        text: `Downloaded ${dl.filename} (${(dl.size_bytes / 1024).toFixed(1)} KB) to ${dl.file_path}.`,
      })
      await refreshBrowserState()
    } catch (err) {
      setBrowserError(err instanceof Error ? err.message : 'Download failed.')
    } finally {
      setBrowserBusy(false)
    }
  }

  // Stage 3 Research Handlers
  const handleStartResearch = async (objective: string) => {
    setStartingResearch(true)
    setBanner(null)
    try {
      const task = await api.startResearch(objective, conversationIdRef.current)
      upsertResearchTask(task)
      setSelectedResearchId(task.id)
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Failed to start research.' })
    } finally {
      setStartingResearch(false)
    }
  }

  const handleCompareResearch = async (payload: {
    objective: string
    subjects?: string[]
    criteria?: string[]
  }) => {
    setStartingResearch(true)
    setBanner(null)
    try {
      const task = await api.compareResearch(payload)
      upsertResearchTask(task)
      setSelectedResearchId(task.id)
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Failed to run comparison.' })
    } finally {
      setStartingResearch(false)
    }
  }

  const handleCancelResearch = async (taskId: number) => {
    try {
      const updated = await api.cancelResearchTask(taskId)
      upsertResearchTask(updated)
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Could not cancel research.' })
    }
  }

  const handleExportReport = async (taskId: number, fmt: 'markdown' | 'html' | 'pdf') => {
    setExportingReport(true)
    try {
      const rep = await api.exportResearchReport(taskId, fmt)
      setBanner({ kind: 'info', text: `Exported ${fmt.toUpperCase()} report to ${rep.file_path}` })
      await refreshResearch()
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Export failed.' })
    } finally {
      setExportingReport(false)
    }
  }

  // Stage 2 Autonomous Agent handlers
  const handlePlanAutonomousGoal = async (goal: string) => {
    setPlanningAgent(true)
    setBanner(null)
    try {
      const res = await api.planAutonomousTask(goal, conversationIdRef.current, true)
      upsertAgentTask(res.task)
      setSelectedAgentTaskId(res.task.id)
      setApprovalDialogTask(res.task)
    } catch (err) {
      setBanner({
        kind: 'error',
        text: err instanceof Error ? err.message : 'Could not plan autonomous task.',
      })
    } finally {
      setPlanningAgent(false)
    }
  }

  const handleApproveAndStartAgent = async (taskId: number, approveHighRisk: boolean) => {
    setAgentBusy(true)
    setBanner(null)
    try {
      const approved = await api.approveAutonomousTask(taskId, approveHighRisk)
      upsertAgentTask(approved)
      setApprovalDialogTask(null)
      const started = await api.startAutonomousTask(taskId)
      upsertAgentTask(started)
      setSelectedAgentTaskId(taskId)
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Could not start task.' })
      void refreshAgentTasks()
    } finally {
      setAgentBusy(false)
    }
  }

  const handleStartAgent = async (taskId: number) => {
    setAgentBusy(true)
    try {
      const started = await api.startAutonomousTask(taskId)
      upsertAgentTask(started)
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Failed to start task.' })
    } finally {
      setAgentBusy(false)
    }
  }

  const handleRejectAgent = async (taskId: number) => {
    setAgentBusy(true)
    try {
      const updated = await api.rejectAutonomousTask(taskId)
      upsertAgentTask(updated)
      setApprovalDialogTask(null)
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Could not reject task.' })
    } finally {
      setAgentBusy(false)
    }
  }

  const handlePauseAgent = async (taskId: number) => {
    try {
      const updated = await api.pauseAutonomousTask(taskId)
      upsertAgentTask(updated)
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Could not pause task.' })
    }
  }

  const handleResumeAgent = async (taskId: number) => {
    try {
      const updated = await api.resumeAutonomousTask(taskId)
      upsertAgentTask(updated)
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Could not resume task.' })
    }
  }

  const handleStopAgent = async (taskId: number) => {
    try {
      const updated = await api.stopAutonomousTask(taskId)
      upsertAgentTask(updated)
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Could not stop task.' })
    }
  }

  const handleClearAgentHistory = async () => {
    try {
      await api.deleteAutonomousHistory()
      await refreshAgentTasks()
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Could not clear history.' })
    }
  }

  // Stage 1 handlers
  const handleChangeMode = async (mode: ProviderMode) => {
    try {
      const res = await api.updateSettings({ settings: { provider_mode: mode } })
      setSettingsData(res)
      void refreshSystem(true)
    } catch (err) {
      setBanner({
        kind: 'error',
        text: err instanceof Error ? err.message : 'Could not change provider mode.',
      })
    }
  }

  const handleToggleTts = async () => {
    try {
      const next = !settings.tts_enabled
      if (!next) voice.stopSpeaking()
      const res = await api.updateSettings({ settings: { tts_enabled: next } })
      setSettingsData(res)
    } catch (err) {
      setBanner({
        kind: 'error',
        text: err instanceof Error ? err.message : 'Could not update voice setting.',
      })
    }
  }

  const handleAutoRefreshChange = async (seconds: number) => {
    try {
      const res = await api.updateSettings({ settings: { screenshot_auto_refresh: seconds } })
      setSettingsData(res)
    } catch {
      // ignore
    }
  }

  const handleApproveAndRun = async (taskId: number, confirmDestructive: boolean) => {
    setBusyTaskId(taskId)
    setBanner(null)
    try {
      await api.approveTask(taskId, confirmDestructive)
      const running = await api.executeTask(taskId)
      setTasks((prev) => prev.map((t) => (t.id === taskId ? running : t)))
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Execution failed.' })
      void refreshTasks()
    } finally {
      setBusyTaskId(null)
    }
  }

  const handleExecute = async (taskId: number) => {
    setBusyTaskId(taskId)
    setBanner(null)
    try {
      const running = await api.executeTask(taskId)
      setTasks((prev) => prev.map((t) => (t.id === taskId ? running : t)))
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Execution failed.' })
      void refreshTasks()
    } finally {
      setBusyTaskId(null)
    }
  }

  const handleReject = async (taskId: number) => {
    setBusyTaskId(taskId)
    try {
      const updated = await api.rejectTask(taskId)
      setTasks((prev) => prev.map((t) => (t.id === taskId ? updated : t)))
      void refreshHistory()
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Could not reject task.' })
    } finally {
      setBusyTaskId(null)
    }
  }

  const handleEmergencyStop = async () => {
    voice.stopSpeaking()
    try {
      const res = await api.emergencyStop()
      setBanner({
        kind: 'info',
        text: res.stopped
          ? `Emergency stop triggered — halted Task #${res.task_id}.`
          : 'Emergency stop signal confirmed (no action was running).',
      })
      await Promise.all([refreshTasks(), refreshAgentTasks(), refreshHistory()])
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Emergency stop failed.' })
    }
  }

  const handleClearTaskHistory = async () => {
    try {
      await api.deleteTaskHistory()
      await refreshTasks()
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Could not clear tasks.' })
    }
  }

  const handleNewConversation = async () => {
    try {
      const res = await api.newConversation()
      await refreshHistory(res.conversation_id)
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Could not start new chat.' })
    }
  }

  const handleSelectConversation = async (id: number) => {
    try {
      await refreshHistory(id)
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Could not load chat.' })
    }
  }

  const handleDeleteConversation = async (id: number) => {
    try {
      await api.deleteHistory(id)
      await refreshHistory(id === conversationId ? null : conversationId)
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Could not delete chat.' })
    }
  }

  const handleClearAllHistory = async () => {
    try {
      await api.deleteHistory(null)
      setConversations([])
      setConversationId(null)
      setMessages([])
      setHistoryOpen(false)
    } catch (err) {
      setBanner({ kind: 'error', text: err instanceof Error ? err.message : 'Could not clear history.' })
    }
  }

  const handleVerifyProviders = async () => {
    setVerifyingAi(true)
    await refreshSystem(true)
    setVerifyingAi(false)
  }

  const activeConversation = conversations.find((c) => c.id === conversationId)
  const tasksById = useMemo(() => {
    const map: Record<number, TaskItem> = {}
    for (const t of tasks) map[t.id] = t
    return map
  }, [tasks])
  const agentTasksById = useMemo(() => {
    const map: Record<number, AgentTask> = {}
    for (const t of agentTasks) map[t.id] = t
    return map
  }, [agentTasks])
  const researchTasksById = useMemo(() => {
    const map: Record<number, ResearchTask> = {}
    for (const t of researchTasks) map[t.id] = t
    return map
  }, [researchTasks])

  const activeResearchTask =
    researchTasks.find((t) => t.id === selectedResearchId) ?? researchTasks[0] ?? null
  const activeComparison: ComparisonResult | null =
    activeResearchTask && 'rows' in (activeResearchTask.comparison || {})
      ? (activeResearchTask.comparison as ComparisonResult)
      : null

  return (
    <div className="mx-auto flex min-h-screen max-w-[1640px] flex-col gap-3.5 p-3 sm:p-4 lg:p-5">
      <Header
        system={system}
        online={online}
        providerMode={settings.provider_mode}
        ttsEnabled={settings.tts_enabled}
        speaking={voice.speaking}
        conversationCount={conversations.length}
        notifUnread={notifUnread}
        onChangeMode={(m) => void handleChangeMode(m)}
        onToggleTts={() => void handleToggleTts()}
        onStopSpeaking={voice.stopSpeaking}
        onEmergencyStop={() => void handleEmergencyStop()}
        onOpenNotifications={() => {
          setWorkspaceTab('intelligence')
          setIntelSubTab('notifications')
        }}
        onOpenHistory={() => setHistoryOpen(true)}
        onOpenSettings={() => setSettingsOpen(true)}
      />

      {banner ? (
        <div
          className={`flex items-center justify-between gap-3 rounded-xl border px-4 py-2.5 text-xs ${
            banner.kind === 'error'
              ? 'border-rose-500/40 bg-rose-500/15 text-rose-200'
              : 'border-cyan-400/40 bg-cyan-500/15 text-cyan-100'
          }`}
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{banner.text}</span>
          </div>
          <button
            type="button"
            onClick={() => setBanner(null)}
            className="rounded p-1 hover:bg-black/20"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      ) : null}

      {/* Main Responsive Workspace Grid */}
      <main className="grid flex-1 grid-cols-1 gap-3.5 lg:grid-cols-12">
        {/* Left: AI Chat Center */}
        <div className="lg:col-span-6 xl:col-span-5">
          <ChatCenter
            messages={messages}
            tasksById={tasksById}
            agentTasksById={agentTasksById}
            researchTasksById={researchTasksById}
            sending={sending}
            input={input}
            attachScreenshot={attachScreenshot}
            autonomousMode={autonomousMode}
            researchMode={researchMode}
            developerMode={developerMode}
            automationMode={automationMode}
            orchestrateMode={orchestrateMode}
            streamMode={streamMode}
            streamingText={streamingText}
            activeToolStatus={activeToolStatus}
            micStatus={voice.micStatus}
            micError={voice.micError}
            recognizedText={voice.recognizedText}
            voiceEngine={voice.engine}
            speaking={voice.speaking}
            conversationTitle={activeConversation?.title || 'New Conversation'}
            onInputChange={setInput}
            onSend={() => void sendMessage()}
            onNewConversation={() => void handleNewConversation()}
            onToggleAttachScreenshot={() => setAttachShotOnce((v) => !v)}
            onToggleAutonomousMode={() => {
              setAutonomousMode((v) => !v)
              setResearchMode(false)
              setDeveloperMode(false)
              setAutomationMode(false)
            }}
            onToggleResearchMode={() => {
              setResearchMode((v) => !v)
              setAutonomousMode(false)
              setDeveloperMode(false)
              setAutomationMode(false)
            }}
            onToggleDeveloperMode={() => {
              setDeveloperMode((v) => !v)
              setAutonomousMode(false)
              setResearchMode(false)
              setAutomationMode(false)
            }}
            onToggleAutomationMode={() => {
              setAutomationMode((v) => !v)
              setAutonomousMode(false)
              setResearchMode(false)
              setDeveloperMode(false)
              setOrchestrateMode(false)
            }}
            onToggleOrchestrateMode={() => {
              setOrchestrateMode((v) => !v)
              setAutonomousMode(false)
              setResearchMode(false)
              setDeveloperMode(false)
              setAutomationMode(false)
            }}
            onToggleStreamMode={() => setStreamMode((v) => !v)}
            onToggleMic={voice.toggleMic}
            onClearMicError={voice.clearMicError}
            onSpeakMessage={(txt) => voice.speak(txt, true)}
            onStopSpeaking={voice.stopSpeaking}
            onSelectAgentTask={(id) => {
              setSelectedAgentTaskId(id)
              setWorkspaceTab('agent')
            }}
            onSelectResearchTask={(id) => {
              setSelectedResearchId(id)
              setWorkspaceTab('research')
            }}
          />
        </div>

        {/* Right: Operator Console Tabs (Agent & Vision | Browser Control | Research & Compare) */}
        <div className="flex flex-col gap-3.5 lg:col-span-6 xl:col-span-7">
          <div className="flynn-panel flex flex-wrap items-center justify-between gap-2 rounded-2xl p-1.5">
            <div className="flex flex-wrap items-center gap-1">
              {[
                { id: 'agent' as const, label: 'Agent & Desktop Vision', icon: Cpu, badge: agentTasks.length },
                { id: 'browser' as const, label: 'Browser Control', icon: Globe, badge: browserTabs.length },
                { id: 'research' as const, label: 'Research & Compare', icon: BookOpen, badge: researchTasks.length },
                { id: 'developer' as const, label: 'Developer Workspace', icon: Code2, badge: devProjects.length },
                { id: 'automation' as const, label: 'Automation & Productivity', icon: Sparkles, badge: autoTasks.length },
                { id: 'intelligence' as const, label: 'Ultimate Intelligence', icon: Brain, badge: notifUnread || agentExecs.length },
              ].map(({ id, label, icon: Icon, badge }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setWorkspaceTab(id)}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-medium transition ${
                    workspaceTab === id
                      ? 'bg-cyan-500/20 text-cyan-100 border border-cyan-400/45 shadow-[0_0_14px_-4px_rgba(34,211,238,0.5)]'
                      : 'border border-transparent text-slate-400 hover:text-slate-100'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5 text-cyan-400" />
                  <span>{label}</span>
                  {badge > 0 ? (
                    <span className="rounded-full bg-slate-900 px-1.5 py-0.2 font-mono-tech text-[10px] text-cyan-300">
                      {badge}
                    </span>
                  ) : null}
                </button>
              ))}
            </div>
          </div>

          {workspaceTab === 'agent' ? (
            <>
              <AutonomousTaskCenter
                tasks={agentTasks}
                selectedTaskId={selectedAgentTaskId}
                wsConnected={wsConnected}
                activeWindow={system?.app.active_window ?? null}
                planning={planningAgent}
                busy={agentBusy}
                recoveryNotice={recoveryNotice}
                onSelectTask={setSelectedAgentTaskId}
                onPlanGoal={(goal) => void handlePlanAutonomousGoal(goal)}
                onOpenApproval={setApprovalDialogTask}
                onStartTask={(id) => void handleStartAgent(id)}
                onRejectTask={(id) => void handleRejectAgent(id)}
                onPauseTask={(id) => void handlePauseAgent(id)}
                onResumeTask={(id) => void handleResumeAgent(id)}
                onStopTask={(id) => void handleStopAgent(id)}
                onClearHistory={() => void handleClearAgentHistory()}
                onDismissRecovery={() => setRecoveryNotice(null)}
              />

              <DesktopMonitor
                screenshot={screenshot}
                screenResolution={system?.screen ?? null}
                visionData={visionData}
                visionElements={visionElements}
                loading={shotLoading}
                analyzing={analyzingVision}
                error={shotError}
                autoRefreshSeconds={settings.screenshot_auto_refresh}
                onRefresh={() => void refreshScreenshot()}
                onAnalyze={() => void handleAnalyzeVision()}
                onChangeAutoRefresh={(s) => void handleAutoRefreshChange(s)}
                onCopyCoords={(x, y) =>
                  setInput((prev) => (prev ? `${prev} (${x}, ${y})` : `Click at (${x}, ${y})`))
                }
              />

              <ActionCenter
                tasks={tasks}
                executorBusy={system?.app.executor.busy ?? false}
                activeActionLabel={system?.app.executor.current_action ?? null}
                busyTaskId={busyTaskId}
                onApproveAndRun={(id, conf) => void handleApproveAndRun(id, conf)}
                onExecute={(id) => void handleExecute(id)}
                onReject={(id) => void handleReject(id)}
                onEmergencyStop={() => void handleEmergencyStop()}
                onClearHistory={() => void handleClearTaskHistory()}
              />
            </>
          ) : null}

          {workspaceTab === 'browser' ? (
            <BrowserControlPanel
              status={browserState}
              tabs={browserTabs}
              pageIntel={pageIntel}
              browserShot={browserShot}
              downloads={downloads}
              busy={browserBusy}
              error={browserError}
              onLaunch={(pers) => void handleBrowserLaunch(pers)}
              onCloseBrowser={() => void handleBrowserClose()}
              onNavigate={(u, pers) => void handleBrowserNavigate(u, pers)}
              onInteract={(a, o) => void handleBrowserInteract(a, o)}
              onNewTab={(u) => void handleBrowserNewTab(u)}
              onSwitchTab={(i) => void handleBrowserSwitchTab(i)}
              onCloseTab={(i) => void handleBrowserCloseTab(i)}
              onReadPage={() => void handleBrowserReadPage()}
              onDownload={(u, c) => void handleBrowserDownload(u, c)}
            />
          ) : null}

          {workspaceTab === 'research' ? (
            <>
              <ResearchCenter
                tasks={researchTasks}
                selectedTaskId={selectedResearchId}
                reports={researchReports}
                starting={startingResearch}
                exporting={exportingReport}
                onSelectTask={setSelectedResearchId}
                onStartResearch={(obj) => void handleStartResearch(obj)}
                onCancelResearch={(id) => void handleCancelResearch(id)}
                onExportReport={(id, fmt) => void handleExportReport(id, fmt)}
              />

              <ComparisonWorkspace
                comparison={activeComparison}
                busy={startingResearch}
                onRunComparison={(p) => void handleCompareResearch(p)}
              />
            </>
          ) : null}

          {workspaceTab === 'developer' ? (
            <DeveloperWorkspace
              projects={devProjects}
              selectedProjectId={selectedProjectId}
              toolchain={toolchain}
              tree={devTree}
              recentChanges={devChanges}
              activeFile={devActiveFile}
              searchResults={devSearchResults}
              architectureSummary={devArchSummary}
              devTasks={devTasks}
              commands={devCommands}
              liveOutput={devLiveOutput}
              pendingCmdApproval={pendingCmdApproval}
              detectedFrameworks={devTestFrameworks}
              testResults={devTestResults}
              reviewResult={devReviewResult}
              debugSessions={devDebugSessions}
              gitStatus={devGitStatus}
              gitDiff={devGitDiff}
              busy={devBusy}
              onSelectProject={(id) => {
                setSelectedProjectId(id)
                setDevActiveFile(null)
                setDevGitDiff(null)
                setDevReviewResult(null)
                void refreshDevWorkspace(id)
              }}
              onCreateProject={(p) =>
                void (async () => {
                  setDevBusy(true)
                  try {
                    const created = await api.devCreateProject(p)
                    await refreshDevWorkspace(created.id)
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Create project failed.' })
                  } finally {
                    setDevBusy(false)
                  }
                })()
              }
              onRegisterProject={(path, name) =>
                void (async () => {
                  setDevBusy(true)
                  try {
                    const reg = await api.devRegisterProject({ path, name })
                    await refreshDevWorkspace(reg.id)
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Register project failed.' })
                  } finally {
                    setDevBusy(false)
                  }
                })()
              }
              onAnalyzeProject={(id) =>
                void (async () => {
                  setDevBusy(true)
                  try {
                    const res = await api.devAnalyzeProject(id)
                    setDevArchSummary(res.architecture?.summary ?? null)
                    setDevTestFrameworks(res.test_frameworks || [])
                    await refreshDevWorkspace(id)
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Analysis failed.' })
                  } finally {
                    setDevBusy(false)
                  }
                })()
              }
              onUnregisterProject={(id) =>
                void (async () => {
                  try {
                    await api.devUnregisterProject(id)
                    setDevActiveFile(null)
                    await refreshDevWorkspace(null)
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Unregister failed.' })
                  }
                })()
              }
              onRefreshToolchain={() =>
                void api.devToolchain(true).then(setToolchain).catch(() => {})
              }
              onSelectFile={(relPath) => {
                if (!selectedProjectId) return
                void api
                  .devReadFile(selectedProjectId, relPath)
                  .then(setDevActiveFile)
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Read failed.' }))
              }}
              onSaveFile={(relPath, content) => {
                if (!selectedProjectId) return
                void (async () => {
                  setDevBusy(true)
                  try {
                    await api.devUpdateFile(selectedProjectId, relPath, content)
                    const [updated, files] = await Promise.all([
                      api.devReadFile(selectedProjectId, relPath),
                      api.devProjectFiles(selectedProjectId),
                    ])
                    setDevActiveFile(updated)
                    setDevChanges(files.recent_changes || [])
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Save failed.' })
                  } finally {
                    setDevBusy(false)
                  }
                })()
              }}
              onCreateFile={(relPath, content) => {
                if (!selectedProjectId) return
                void (async () => {
                  setDevBusy(true)
                  try {
                    await api.devCreateFile(selectedProjectId, relPath, content)
                    await refreshDevWorkspace(selectedProjectId)
                    const f = await api.devReadFile(selectedProjectId, relPath)
                    setDevActiveFile(f)
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Create file failed.' })
                  } finally {
                    setDevBusy(false)
                  }
                })()
              }}
              onCreateFolder={(relPath) => {
                if (!selectedProjectId) return
                void api
                  .devCreateFolder(selectedProjectId, relPath)
                  .then(() => refreshDevWorkspace(selectedProjectId))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Create folder failed.' }))
              }}
              onSearchCode={(query) => {
                if (!selectedProjectId || !query) {
                  setDevSearchResults([])
                  return
                }
                void api
                  .devProjectFiles(selectedProjectId, query)
                  .then((r) => setDevSearchResults(r.matches || []))
                  .catch(() => setDevSearchResults([]))
              }}
              onPlanTask={(objective) =>
                void (async () => {
                  setDevBusy(true)
                  try {
                    const t = await api.devCreateTask({ objective, project_id: selectedProjectId })
                    upsertDevTask(t)
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Planning failed.' })
                  } finally {
                    setDevBusy(false)
                  }
                })()
              }
              onApproveTask={(taskId, approveCmds) =>
                void (async () => {
                  setDevBusy(true)
                  try {
                    const t = await api.devApproveTask(taskId, approveCmds)
                    upsertDevTask(t)
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Task approval failed.' })
                  } finally {
                    setDevBusy(false)
                  }
                })()
              }
              onCancelTask={(taskId) =>
                void api.devCancelTask(taskId).then(upsertDevTask).catch(() => {})
              }
              onRunReview={() => {
                if (!selectedProjectId) return
                void (async () => {
                  setDevBusy(true)
                  try {
                    setDevReviewResult(await api.devReviewCode(selectedProjectId, true))
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Code review failed.' })
                  } finally {
                    setDevBusy(false)
                  }
                })()
              }}
              onAnalyzeError={(errorText) => {
                if (!selectedProjectId) return
                void (async () => {
                  setDevBusy(true)
                  try {
                    const d = await api.devDebugAnalyze(selectedProjectId, errorText)
                    setDevDebugSessions((prev) => [d, ...prev])
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Debug analysis failed.' })
                  } finally {
                    setDevBusy(false)
                  }
                })()
              }}
              onApplyDebugFix={(debugId) =>
                void (async () => {
                  setDevBusy(true)
                  try {
                    const updated = await api.devDebugApply(debugId, true)
                    setDevDebugSessions((prev) => prev.map((d) => (d.id === debugId ? updated : d)))
                    if (selectedProjectId) await refreshDevWorkspace(selectedProjectId)
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Applying fix failed.' })
                  } finally {
                    setDevBusy(false)
                  }
                })()
              }
              onRunCommand={(command, approved) => {
                if (!selectedProjectId) {
                  setBanner({ kind: 'error', text: 'Select or create a project first.' })
                  return
                }
                void (async () => {
                  setDevBusy(true)
                  setPendingCmdApproval(null)
                  try {
                    const rec = await api.devExecuteCommand({ project_id: selectedProjectId, command, approved })
                    setDevCommands((prev) => [rec, ...prev.filter((c) => c.command_id !== rec.command_id)])
                  } catch (e: unknown) {
                    const errObj = e as { status?: number; message?: string; payload?: { detail?: { risk_level?: number; message?: string } } }
                    if (errObj?.status === 409 && errObj?.payload?.detail?.risk_level) {
                      setPendingCmdApproval({
                        command,
                        message: errObj.payload.detail.message || errObj.message || 'Approval required.',
                        riskLevel: errObj.payload.detail.risk_level,
                      })
                    } else {
                      setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Command failed.' })
                    }
                  } finally {
                    setDevBusy(false)
                  }
                })()
              }}
              onCancelCommand={(cid) =>
                void api.devCancelCommand(cid).catch(() => {})
              }
              onDismissCmdApproval={() => setPendingCmdApproval(null)}
              onRunTests={(scope) => {
                if (!selectedProjectId) {
                  setBanner({ kind: 'error', text: 'Select or create a project first.' })
                  return
                }
                void (async () => {
                  setDevBusy(true)
                  try {
                    const res = await api.devRunTests(selectedProjectId, scope)
                    setDevTestResults((prev) => [...res.results, ...prev])
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Tests failed to execute.' })
                  } finally {
                    setDevBusy(false)
                  }
                })()
              }}
              onRefreshGit={() => {
                if (!selectedProjectId) return
                void api.devGitStatus(selectedProjectId).then(setDevGitStatus).catch(() => {})
              }}
              onLoadGitDiff={(staged) => {
                if (!selectedProjectId) return
                void api.devGitDiff(selectedProjectId, staged).then(setDevGitDiff).catch(() => {})
              }}
              onGitCheckpoint={() => {
                if (!selectedProjectId) return
                void api
                  .devGitCheckpoint(selectedProjectId)
                  .then((r) => setBanner({ kind: 'info', text: r.created ? `Git checkpoint created (${r.dirty_files.length} dirty file(s) preserved).` : 'Not a Git repo.' }))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Checkpoint failed.' }))
              }}
              onGitBranch={(name) => {
                if (!selectedProjectId) return
                void api
                  .devGitBranch(selectedProjectId, name)
                  .then(setDevGitStatus)
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Branch creation failed.' }))
              }}
              onGitCommit={(msg, approved) => {
                if (!selectedProjectId) return
                void api
                  .devGitCommit(selectedProjectId, msg, approved)
                  .then((r) => {
                    setDevGitStatus(r.status)
                    setBanner({ kind: 'info', text: `Committed ${r.commit_hash?.slice(0, 7) || ''}` })
                  })
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Commit failed.' }))
              }}
              onGitPush={(approved) => {
                if (!selectedProjectId) return
                void api
                  .devGitPush(selectedProjectId, approved)
                  .then(() => setBanner({ kind: 'info', text: 'Push completed.' }))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Push failed.' }))
              }}
            />
          ) : null}

          {workspaceTab === 'automation' ? (
            <AutomationWorkspace
              tasks={autoTasks}
              logs={autoLogs}
              workflows={workflows}
              schedules={schedules}
              workspaces={autoWorkspaces}
              fileResults={fileResults}
              duplicates={duplicates}
              organizePreview={orgPreview}
              processes={processes}
              installedApps={installedApps}
              profiles={appProfiles}
              memoryItems={memItems}
              memoryCategories={memCategories}
              clipboardEnabled={clipEnabled}
              clipboardResult={clipResult}
              busy={autoBusy}
              onCreateTask={(inst) =>
                void (async () => {
                  setAutoBusy(true)
                  try {
                    upsertAutoTask(await api.autoCreateTask(inst))
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Plan failed.' })
                  } finally {
                    setAutoBusy(false)
                  }
                })()
              }
              onApproveTask={(id, hr) =>
                void (async () => {
                  setAutoBusy(true)
                  try {
                    upsertAutoTask(await api.autoApproveTask(id, hr))
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Approval failed.' })
                  } finally {
                    setAutoBusy(false)
                  }
                })()
              }
              onRejectTask={(id) => void api.autoRejectTask(id).then(upsertAutoTask).catch(() => {})}
              onPauseTask={(id) => void api.autoPauseTask(id).then(upsertAutoTask).catch(() => {})}
              onResumeTask={(id) => void api.autoResumeTask(id).then(upsertAutoTask).catch(() => {})}
              onCancelTask={(id) => void api.autoCancelTask(id).then(upsertAutoTask).catch(() => {})}
              onCreateWorkflow={(p) =>
                void api
                  .createWorkflow(p)
                  .then((wf) => setWorkflows((prev) => [wf, ...prev]))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Workflow failed.' }))
              }
              onToggleWorkflow={(id, en) =>
                void api
                  .updateWorkflow(id, { enabled: en })
                  .then((wf) => setWorkflows((prev) => prev.map((w) => (w.id === id ? wf : w))))
                  .catch(() => {})
              }
              onRunWorkflow={(id) =>
                void api
                  .runWorkflow(id, true)
                  .then((r) => {
                    if (r.task) upsertAutoTask(r.task)
                    if (!r.executed && r.reason) setBanner({ kind: 'info', text: r.reason })
                    void refreshAutomation()
                  })
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Run failed.' }))
              }
              onDeleteWorkflow={(id) =>
                void api
                  .deleteWorkflow(id)
                  .then(() => setWorkflows((prev) => prev.filter((w) => w.id !== id)))
                  .catch(() => {})
              }
              onCreateSchedule={(p) =>
                void api
                  .createSchedule(p)
                  .then((sc) => setSchedules((prev) => [sc, ...prev]))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Schedule failed.' }))
              }
              onToggleSchedule={(id, st) =>
                void api
                  .updateSchedule(id, { status: st })
                  .then((sc) => setSchedules((prev) => prev.map((s) => (s.id === id ? sc : s))))
                  .catch(() => {})
              }
              onRunScheduleNow={(id) =>
                void api
                  .runScheduleNow(id)
                  .then(() => refreshAutomation())
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Run failed.' }))
              }
              onDeleteSchedule={(id) =>
                void api
                  .deleteSchedule(id)
                  .then(() => setSchedules((prev) => prev.filter((s) => s.id !== id)))
                  .catch(() => {})
              }
              onSearchFiles={(dir, q, ext, minMb) =>
                void api
                  .searchFiles(dir, q, ext, minMb)
                  .then((r) => setFileResults(r.files))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Search failed.' }))
              }
              onFindDuplicates={(dir) =>
                void api
                  .findDuplicates(dir)
                  .then((r) => setDuplicates(r.groups))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Duplicate scan failed.' }))
              }
              onPreviewOrganize={(dir) =>
                void api
                  .organizeFiles({ directory: dir, preview_only: true })
                  .then((r) => setOrgPreview(r.planned || []))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Preview failed.' }))
              }
              onApplyOrganize={(dir) =>
                void api
                  .organizeFiles({ directory: dir, preview_only: false, create_backup: true, approved: true })
                  .then((r) => {
                    setOrgPreview(null)
                    setBanner({ kind: 'info', text: `Organized ${r.moved_count ?? 0} file(s) with backup.` })
                  })
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Organize failed.' }))
              }
              onAddWorkspace={(p) =>
                void api
                  .addFileWorkspace(p)
                  .then((ws) => setAutoWorkspaces((prev) => [ws, ...prev]))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Workspace rejected.' }))
              }
              onRefreshApps={(sortBy) =>
                void api
                  .runningApps(sortBy)
                  .then((r) => setProcesses(r.processes))
                  .catch(() => {})
              }
              onLaunchApp={(app) =>
                void api
                  .launchApp(app)
                  .then((r) => setBanner({ kind: 'info', text: `Launched ${r.label} (PID ${r.pid}).` }))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Launch failed.' }))
              }
              onCloseApp={(pid, name, force) =>
                void api
                  .closeApp({ pid, name, force, approved: true })
                  .then(() => {
                    setBanner({ kind: 'info', text: `Closed ${name}.` })
                    void api.runningApps('ram').then((r) => setProcesses(r.processes)).catch(() => {})
                  })
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Close blocked.' }))
              }
              onLaunchProfile={(name) =>
                void api
                  .launchAppProfile(name)
                  .then(() => setBanner({ kind: 'info', text: `Launched profile '${name}'.` }))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Profile failed.' }))
              }
              onSearchMemory={(cat, q) =>
                void api
                  .personalMemory(cat || undefined, q || undefined)
                  .then((r) => setMemItems(r.items))
                  .catch(() => {})
              }
              onAddMemory={(p) =>
                void api
                  .addPersonalMemory(p)
                  .then((it) => setMemItems((prev) => [it, ...prev]))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Memory rejected.' }))
              }
              onDeleteMemory={(id) =>
                void api
                  .deletePersonalMemory(id)
                  .then(() => setMemItems((prev) => prev.filter((m) => m.id !== id)))
                  .catch(() => {})
              }
              onToggleClipboard={(en) =>
                void api
                  .setClipboardEnabled(en)
                  .then((r) => setClipEnabled(r.enabled))
                  .catch(() => {})
              }
              onProcessClipboard={(a) =>
                void api
                  .processClipboard({ action: a, permission_granted: true, save_snippet: a === 'save_snippet' })
                  .then((r) => {
                    setClipResult(r.result)
                    if (r.saved) void refreshAutomation()
                  })
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Clipboard blocked.' }))
              }
            />
          ) : null}

          {workspaceTab === 'intelligence' ? (
            <IntelligenceWorkspace
              activeSubTab={intelSubTab}
              onChangeSubTab={setIntelSubTab}
              settings={settings}
              busy={intelBusy}
              voiceCapabilities={voiceCaps}
              voiceSession={voiceSession}
              voiceSettings={voiceCfg}
              micStatus={voice.micStatus}
              voiceEngine={voice.engine}
              speaking={voice.speaking}
              recognizedText={voice.recognizedText}
              inputDevices={voice.inputDevices}
              outputDevices={voice.outputDevices}
              onStartVoiceSession={(micPerm, mode, wake) =>
                void api
                  .voiceSessionStart({
                    mic_permission_granted: micPerm,
                    mode,
                    input_device: voiceCfg?.voice_input_device || '',
                    output_device: voiceCfg?.voice_output_device || '',
                    wake_word_enabled: wake,
                  })
                  .then((r) => setVoiceSession(r.session))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Voice session denied.' }))
              }
              onStopVoiceSession={() =>
                void api
                  .voiceSessionStop(voiceSession?.session_uid)
                  .then(() => setVoiceSession(null))
                  .catch(() => {})
              }
              onToggleMic={voice.toggleMic}
              onInterruptVoice={() => voice.stopSpeaking()}
              onUpdateVoiceSettings={(patch) =>
                void api
                  .updateVoiceSettings(patch)
                  .then((r) => setVoiceCfg(r.settings))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Voice update failed.' }))
              }
              onTestSpeak={(txt) =>
                void (async () => {
                  const eng = voiceCfg?.tts_engine || 'browser'
                  if (eng === 'browser') {
                    voice.speak(txt, true)
                    return
                  }
                  try {
                    const res = await api.voiceSpeak({ text: txt, engine: eng, rate: voiceCfg?.tts_rate })
                    if (res.audio_b64 && res.mime) {
                      const audio = new Audio(`data:${res.mime};base64,${res.audio_b64}`)
                      void audio.play()
                    } else {
                      voice.speak(txt, true)
                    }
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'TTS failed.' })
                  }
                })()
              }
              assets={mmAssets}
              onUploadAsset={(file) =>
                void (async () => {
                  setIntelBusy(true)
                  try {
                    const res = await api.uploadMultimodal(file)
                    setMmAssets((prev) => [res.asset, ...prev])
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Upload failed.' })
                  } finally {
                    setIntelBusy(false)
                  }
                })()
              }
              onAnalyzeAsset={(assetId, prompt, task, ack) =>
                void (async () => {
                  setIntelBusy(true)
                  try {
                    const res = await api.analyzeMultimodal({ asset_id: assetId, prompt, task, disclosure_acknowledged: ack, use_ai: true })
                    setMmAssets((prev) => prev.map((a) => (a.asset_uid === assetId ? res.asset : a)))
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Analysis failed.' })
                  } finally {
                    setIntelBusy(false)
                  }
                })()
              }
              onDeleteAsset={(uid) =>
                void api
                  .deleteMultimodalAsset(uid)
                  .then(() => setMmAssets((prev) => prev.filter((a) => a.asset_uid !== uid)))
                  .catch(() => {})
              }
              screenSharing={screenSharing}
              screenWindows={screenWins}
              screenCapture={screenCap}
              screenAnalysis={screenAnalysis}
              onRefreshWindows={() => void api.screenWindows().then((r) => setScreenWins(r.windows)).catch(() => {})}
              onCaptureScreen={(mode, hwnd) =>
                void (async () => {
                  setIntelBusy(true)
                  try {
                    const cap = await api.screenCapture({ mode, hwnd })
                    setScreenCap(cap)
                    setScreenSharing(true)
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Capture failed.' })
                  } finally {
                    setIntelBusy(false)
                  }
                })()
              }
              onAnalyzeScreen={(prompt, disclosureAck, useAi) =>
                void (async () => {
                  setIntelBusy(true)
                  try {
                    const res = await api.screenAnalyze({ capture_id: screenCap?.capture_id, prompt, use_ai: useAi, disclosure_acknowledged: disclosureAck })
                    setScreenAnalysis(res)
                    setScreenSharing(true)
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Screen analysis failed.' })
                  } finally {
                    setIntelBusy(false)
                  }
                })()
              }
              onStopScreenSharing={() =>
                void api
                  .screenStopSharing()
                  .then(() => {
                    setScreenSharing(false)
                    setScreenCap(null)
                    setScreenAnalysis(null)
                  })
                  .catch(() => {})
              }
              agents={specAgents}
              agentExecutions={agentExecs}
              agentDelegations={agentDelegs}
              onToggleAgent={(agentId, enabled) =>
                void api
                  .agentUpdate(agentId, { enabled })
                  .then((r) => setSpecAgents((prev) => prev.map((a) => (a.agent_id === agentId ? r.agent : a))))
                  .catch(() => {})
              }
              onExecuteAgent={(goal, agentId) =>
                void (async () => {
                  setIntelBusy(true)
                  try {
                    const res = await api.agentExecute({ goal, agent_id: agentId, conversation_id: conversationIdRef.current })
                    setAgentExecs((prev) => [res.execution, ...prev.filter((x) => x.id !== res.execution.id)])
                    void api.agentDelegations().then((d) => setAgentDelegs(d.delegations)).catch(() => {})
                  } catch (e) {
                    setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Agent execution failed.' })
                  } finally {
                    setIntelBusy(false)
                  }
                })()
              }
              onApproveAgentExec={(execId) =>
                void api
                  .agentApproveExec(execId)
                  .then((r) => setAgentExecs((prev) => prev.map((x) => (x.id === execId ? r.execution : x))))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Approve failed.' }))
              }
              onCancelAgentExec={(execId) =>
                void api
                  .agentCancelExec(execId)
                  .then((r) => setAgentExecs((prev) => prev.map((x) => (x.id === execId ? r.execution : x))))
                  .catch(() => {})
              }
              ltMemory={ltMemory}
              ltCategories={ltCategories}
              onSearchLtMemory={(q, cat) =>
                void (q.trim()
                  ? api.ltMemorySearch(q, cat || undefined).then((r) => setLtMemory(r.items))
                  : api.ltMemoryList(cat || undefined).then((r) => setLtMemory(r.items))
                ).catch(() => {})
              }
              onCreateLtMemory={(category, title, content) =>
                void api
                  .ltMemoryCreate({ category, title, content })
                  .then((r) => setLtMemory((prev) => [r.item, ...prev.filter((m) => m.id !== r.item.id)]))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Memory rejected.' }))
              }
              onApproveLtMemory={(id) =>
                void api
                  .ltMemoryUpdate(id, { approved: true })
                  .then((r) => setLtMemory((prev) => prev.map((m) => (m.id === id ? r.item : m))))
                  .catch(() => {})
              }
              onDeleteLtMemory={(id) =>
                void api
                  .ltMemoryDelete(id)
                  .then(() => setLtMemory((prev) => prev.filter((m) => m.id !== id)))
                  .catch(() => {})
              }
              onExportLtMemory={(fmt) =>
                void api
                  .ltMemoryExport(fmt)
                  .then((r) => {
                    const txt = fmt === 'markdown' ? (r.content || '') : JSON.stringify(r.entries || [], null, 2)
                    const blob = new Blob([txt], { type: fmt === 'markdown' ? 'text/markdown' : 'application/json' })
                    const url = URL.createObjectURL(blob)
                    const a = document.createElement('a')
                    a.href = url
                    a.download = `flynn-memory.${fmt === 'markdown' ? 'md' : 'json'}`
                    a.click()
                    URL.revokeObjectURL(url)
                  })
                  .catch(() => {})
              }
              notifications={notifications}
              notifUnread={notifUnread}
              notifSettings={notifSettings}
              onCheckNotifications={() =>
                void api
                  .checkNotificationsNow()
                  .then(() => api.notifications())
                  .then((r) => {
                    setNotifications(r.notifications)
                    setNotifUnread(r.unread_count)
                  })
                  .catch(() => {})
              }
              onMarkAllRead={() =>
                void api
                  .markNotificationsRead({ all: true })
                  .then((r) => {
                    setNotifUnread(r.unread_count)
                    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })))
                  })
                  .catch(() => {})
              }
              onDeleteNotification={(id) =>
                void api
                  .deleteNotification(id)
                  .then(() => setNotifications((prev) => prev.filter((n) => n.id !== id)))
                  .catch(() => {})
              }
              onUpdateNotifSettings={(patch) =>
                void api
                  .updateNotificationSettings(patch)
                  .then((r) => setNotifSettings(r.settings))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Notification settings failed.' }))
              }
              resources={sysResDetail}
              onUpdateSettings={(patch) =>
                void api
                  .updateSettings({ settings: patch })
                  .then((u) => setSettingsData(u))
                  .catch((e) => setBanner({ kind: 'error', text: e instanceof Error ? e.message : 'Settings update failed.' }))
              }
              onCleanup={() =>
                void api
                  .systemCleanup()
                  .then((r) => {
                    setBanner({ kind: 'info', text: `Cleanup finished: removed ${String(r.removed_assets ?? 0)} expired asset(s).` })
                    void refreshIntelligence()
                  })
                  .catch(() => {})
              }
              onRefreshResources={() => void api.systemResources().then(setSysResDetail).catch(() => {})}
            />
          ) : null}

          <SystemMonitor
            system={system}
            refreshing={verifyingAi}
            onRefreshProviders={() => void handleVerifyProviders()}
          />
        </div>
      </main>

      <ApprovalDialog
        task={approvalDialogTask}
        busy={agentBusy}
        onApproveAndStart={(id, hr) => void handleApproveAndStartAgent(id, hr)}
        onReject={(id) => void handleRejectAgent(id)}
        onClose={() => setApprovalDialogTask(null)}
      />

      <HistoryDrawer
        open={historyOpen}
        conversations={conversations}
        activeId={conversationId}
        onClose={() => setHistoryOpen(false)}
        onSelect={(id) => void handleSelectConversation(id)}
        onNew={() => void handleNewConversation()}
        onDelete={(id) => void handleDeleteConversation(id)}
        onClearAll={() => void handleClearAllHistory()}
      />

      <SettingsModal
        open={settingsOpen}
        data={settingsData}
        voices={voice.voices}
        forceWhisper={voice.forceWhisper}
        onSetForceWhisper={voice.setForceWhisper}
        onClose={() => setSettingsOpen(false)}
        onSaved={(updated) => {
          setSettingsData(updated)
          void refreshSystem(true)
        }}
        onTestVoice={(txt) => voice.speak(txt, true)}
      />
    </div>
  )
}
