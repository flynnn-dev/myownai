import { useState } from 'react'
import { Bell, Bot, Brain, Eye, Image as ImageIcon, Mic, Sliders } from 'lucide-react'
import type { MicStatus, VoiceEngine } from '../hooks/useVoice'
import type {
  AgentDelegationItem,
  AgentExecutionItem,
  FlynnSettings,
  LongTermMemoryEntry,
  MultimodalAsset,
  NotificationItem,
  NotificationSettingsData,
  ScreenIntelAnalysis,
  ScreenIntelCapture,
  ScreenWindowItem,
  SpecializedAgent,
  SystemResourcesDetail,
  VoiceCapabilities,
  VoiceSessionItem,
  VoiceSettingsData,
} from '../types/flynn'
import { AgentControlPanel } from './AgentControlPanel'
import { IntelligenceSettingsPanel } from './IntelligenceSettingsPanel'
import { LongTermMemoryPanel } from './LongTermMemoryPanel'
import { MultimodalWorkspacePanel } from './MultimodalWorkspacePanel'
import { NotificationsPanel } from './NotificationsPanel'
import { ScreenIntelligencePanel } from './ScreenIntelligencePanel'
import { VoiceControlPanel } from './VoiceControlPanel'

export type IntelligenceSubTab =
  | 'voice'
  | 'multimodal'
  | 'screen'
  | 'agents'
  | 'memory'
  | 'notifications'
  | 'settings'

interface IntelligenceWorkspaceProps {
  activeSubTab: IntelligenceSubTab
  onChangeSubTab: (tab: IntelligenceSubTab) => void
  settings: FlynnSettings
  busy: boolean
  // Voice
  voiceCapabilities: VoiceCapabilities | null
  voiceSession: VoiceSessionItem | null
  voiceSettings: VoiceSettingsData | null
  micStatus: MicStatus
  voiceEngine: VoiceEngine
  speaking: boolean
  recognizedText: string
  inputDevices: MediaDeviceInfo[]
  outputDevices: MediaDeviceInfo[]
  onStartVoiceSession: (micPermission: boolean, mode: 'push_to_talk' | 'hands_free', wakeEnabled: boolean) => void
  onStopVoiceSession: () => void
  onToggleMic: () => void
  onInterruptVoice: () => void
  onUpdateVoiceSettings: (patch: Partial<VoiceSettingsData>) => void
  onTestSpeak: (text: string) => void
  // Multimodal
  assets: MultimodalAsset[]
  onUploadAsset: (file: File) => void
  onAnalyzeAsset: (assetId: string, prompt: string, task: string, ack: boolean) => void
  onDeleteAsset: (assetUid: string) => void
  // Screen Intel
  screenSharing: boolean
  screenWindows: ScreenWindowItem[]
  screenCapture: ScreenIntelCapture | null
  screenAnalysis: ScreenIntelAnalysis | null
  onRefreshWindows: () => void
  onCaptureScreen: (mode: 'desktop' | 'window' | 'region', hwnd?: number | null) => void
  onAnalyzeScreen: (prompt: string, disclosureAck: boolean, useAi: boolean) => void
  onStopScreenSharing: () => void
  // Agents
  agents: SpecializedAgent[]
  agentExecutions: AgentExecutionItem[]
  agentDelegations: AgentDelegationItem[]
  onToggleAgent: (agentId: string, enabled: boolean) => void
  onExecuteAgent: (goal: string, agentId: string | null) => void
  onApproveAgentExec: (execId: number) => void
  onCancelAgentExec: (execId: number) => void
  // Long-Term Memory
  ltMemory: LongTermMemoryEntry[]
  ltCategories: string[]
  onSearchLtMemory: (q: string, category: string) => void
  onCreateLtMemory: (category: string, title: string, content: string) => void
  onApproveLtMemory: (id: number) => void
  onDeleteLtMemory: (id: number) => void
  onExportLtMemory: (fmt: 'json' | 'markdown') => void
  // Notifications
  notifications: NotificationItem[]
  notifUnread: number
  notifSettings: NotificationSettingsData | null
  onCheckNotifications: () => void
  onMarkAllRead: () => void
  onDeleteNotification: (id: number) => void
  onUpdateNotifSettings: (patch: Partial<NotificationSettingsData>) => void
  // Resources & Intelligence settings
  resources: SystemResourcesDetail | null
  onUpdateSettings: (patch: Partial<FlynnSettings>) => void
  onCleanup: () => void
  onRefreshResources: () => void
}

export function IntelligenceWorkspace(props: IntelligenceWorkspaceProps) {
  const [subFallback, setSubFallback] = useState<IntelligenceSubTab>('voice')
  const tab = props.activeSubTab || subFallback
  const setTab = props.onChangeSubTab || setSubFallback

  const tabs: Array<{ id: IntelligenceSubTab; label: string; icon: typeof Mic; badge?: number }> = [
    { id: 'voice', label: 'Voice', icon: Mic },
    { id: 'multimodal', label: 'Multimodal', icon: ImageIcon, badge: props.assets.length },
    { id: 'screen', label: 'Screen Intel', icon: Eye },
    { id: 'agents', label: 'Agents', icon: Bot, badge: props.agentExecutions.length },
    { id: 'memory', label: 'Long-Term Memory', icon: Brain, badge: props.ltMemory.length },
    { id: 'notifications', label: 'Notifications', icon: Bell, badge: props.notifUnread },
    { id: 'settings', label: 'Intelligence', icon: Sliders },
  ]

  return (
    <section className="flynn-panel flex flex-col gap-3.5 rounded-2xl p-4">
      <div className="flex flex-wrap items-center gap-1 border-b border-cyan-500/15 pb-2.5">
        {tabs.map(({ id, label, icon: Icon, badge }) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[11px] font-medium transition ${
              tab === id
                ? 'border border-cyan-400/45 bg-cyan-500/20 text-cyan-100'
                : 'border border-transparent text-slate-400 hover:text-slate-100'
            }`}
          >
            <Icon className="h-3.5 w-3.5 text-cyan-400" />
            <span>{label}</span>
            {badge && badge > 0 ? (
              <span className="rounded-full bg-slate-900 px-1.5 py-0.2 font-mono-tech text-[10px] text-cyan-300">
                {badge}
              </span>
            ) : null}
          </button>
        ))}
      </div>

      {tab === 'voice' ? (
        <VoiceControlPanel
          capabilities={props.voiceCapabilities}
          session={props.voiceSession}
          voiceSettings={props.voiceSettings}
          micStatus={props.micStatus}
          voiceEngine={props.voiceEngine}
          speaking={props.speaking}
          recognizedText={props.recognizedText}
          inputDevices={props.inputDevices}
          outputDevices={props.outputDevices}
          onStartSession={props.onStartVoiceSession}
          onStopSession={props.onStopVoiceSession}
          onToggleMic={props.onToggleMic}
          onInterrupt={props.onInterruptVoice}
          onUpdateSettings={props.onUpdateVoiceSettings}
          onTestSpeak={props.onTestSpeak}
        />
      ) : null}

      {tab === 'multimodal' ? (
        <MultimodalWorkspacePanel
          assets={props.assets}
          busy={props.busy}
          onUpload={props.onUploadAsset}
          onAnalyze={props.onAnalyzeAsset}
          onDelete={props.onDeleteAsset}
        />
      ) : null}

      {tab === 'screen' ? (
        <ScreenIntelligencePanel
          sharingActive={props.screenSharing}
          windows={props.screenWindows}
          capture={props.screenCapture}
          analysis={props.screenAnalysis}
          busy={props.busy}
          onRefreshWindows={props.onRefreshWindows}
          onCapture={props.onCaptureScreen}
          onAnalyze={props.onAnalyzeScreen}
          onStopSharing={props.onStopScreenSharing}
        />
      ) : null}

      {tab === 'agents' ? (
        <AgentControlPanel
          agents={props.agents}
          executions={props.agentExecutions}
          delegations={props.agentDelegations}
          busy={props.busy}
          onToggleAgent={props.onToggleAgent}
          onExecute={props.onExecuteAgent}
          onApprove={props.onApproveAgentExec}
          onCancel={props.onCancelAgentExec}
        />
      ) : null}

      {tab === 'memory' ? (
        <LongTermMemoryPanel
          items={props.ltMemory}
          categories={props.ltCategories}
          onSearch={props.onSearchLtMemory}
          onCreate={props.onCreateLtMemory}
          onApprove={props.onApproveLtMemory}
          onDelete={props.onDeleteLtMemory}
          onExport={props.onExportLtMemory}
        />
      ) : null}

      {tab === 'notifications' ? (
        <NotificationsPanel
          items={props.notifications}
          settings={props.notifSettings}
          onCheckNow={props.onCheckNotifications}
          onMarkAllRead={props.onMarkAllRead}
          onDelete={props.onDeleteNotification}
          onUpdateSettings={props.onUpdateNotifSettings}
        />
      ) : null}

      {tab === 'settings' ? (
        <IntelligenceSettingsPanel
          settings={props.settings}
          resources={props.resources}
          onUpdateSettings={props.onUpdateSettings}
          onCleanup={props.onCleanup}
          onRefresh={props.onRefreshResources}
        />
      ) : null}
    </section>
  )
}
