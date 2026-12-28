import { useState } from 'react'
import { Activity, Brain, CalendarClock, Cpu, FolderTree, Sparkles, Workflow } from 'lucide-react'
import { ActivityLogPanel } from './ActivityLogPanel'
import { AppManagerPanel } from './AppManagerPanel'
import { AutomationCenterPanel } from './AutomationCenterPanel'
import { FileManagerPanel } from './FileManagerPanel'
import { MemoryManagerPanel } from './MemoryManagerPanel'
import { SchedulerPanel } from './SchedulerPanel'
import { WorkflowBuilderPanel } from './WorkflowBuilderPanel'
import type {
  AppProfileItem,
  AutomationLogItem,
  AutomationTask,
  AutomationWorkspaceItem,
  DuplicateGroup,
  FileSearchResult,
  InstalledAppItem,
  PersonalMemoryItem,
  RunningProcessItem,
  ScheduledTaskItem,
  WorkflowItem,
} from '../types/flynn'

interface AutomationWorkspaceProps {
  tasks: AutomationTask[]
  logs: AutomationLogItem[]
  workflows: WorkflowItem[]
  schedules: ScheduledTaskItem[]
  workspaces: AutomationWorkspaceItem[]
  fileResults: FileSearchResult[]
  duplicates: DuplicateGroup[]
  organizePreview: Array<{ src: string; dst: string; category: string; collision: boolean }> | null
  processes: RunningProcessItem[]
  installedApps: InstalledAppItem[]
  profiles: AppProfileItem[]
  memoryItems: PersonalMemoryItem[]
  memoryCategories: string[]
  clipboardEnabled: boolean
  clipboardResult: string | null
  busy: boolean
  onCreateTask: (instruction: string) => void
  onApproveTask: (id: number, hr: boolean) => void
  onRejectTask: (id: number) => void
  onPauseTask: (id: number) => void
  onResumeTask: (id: number) => void
  onCancelTask: (id: number) => void
  onCreateWorkflow: (p: {
    name: string
    description: string
    trigger_type: string
    steps: Array<{ action_type: string; params: Record<string, unknown>; description: string }>
  }) => void
  onToggleWorkflow: (id: number, enabled: boolean) => void
  onRunWorkflow: (id: number) => void
  onDeleteWorkflow: (id: number) => void
  onCreateSchedule: (p: {
    name: string
    schedule_type: 'once' | 'daily' | 'weekly' | 'monthly' | 'custom_interval'
    schedule_config: Record<string, unknown>
    timezone: string
    instruction: string
    requires_approval: boolean
  }) => void
  onToggleSchedule: (id: number, status: 'active' | 'paused') => void
  onRunScheduleNow: (id: number) => void
  onDeleteSchedule: (id: number) => void
  onSearchFiles: (dir: string, q?: string, ext?: string, minSizeMb?: number) => void
  onFindDuplicates: (dir: string) => void
  onPreviewOrganize: (dir: string) => void
  onApplyOrganize: (dir: string) => void
  onAddWorkspace: (path: string) => void
  onRefreshApps: (sortBy: 'ram' | 'cpu') => void
  onLaunchApp: (app: string) => void
  onCloseApp: (pid: number, name: string, force: boolean) => void
  onLaunchProfile: (name: string) => void
  onSearchMemory: (category: string, q: string) => void
  onAddMemory: (p: { category: string; title: string; content: string }) => void
  onDeleteMemory: (id: number) => void
  onToggleClipboard: (enabled: boolean) => void
  onProcessClipboard: (a: 'summarize' | 'rewrite' | 'translate' | 'format_code' | 'save_snippet') => void
}

type AutoSubTab = 'center' | 'workflows' | 'files' | 'apps' | 'scheduler' | 'memory' | 'logs'

export function AutomationWorkspace(props: AutomationWorkspaceProps) {
  const [subTab, setSubTab] = useState<AutoSubTab>('center')

  return (
    <section className="flynn-panel flex flex-col gap-3 rounded-2xl p-4">
      <div className="flex items-center gap-2">
        <Sparkles className="h-4 w-4 text-cyan-400" />
        <h2 className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-200">
          Automation & Productivity
        </h2>
      </div>

      <div className="flex flex-wrap gap-1 border-b border-slate-800 pb-2">
        {[
          { id: 'center' as const, label: 'Center', icon: Sparkles },
          { id: 'workflows' as const, label: 'Workflows', icon: Workflow },
          { id: 'files' as const, label: 'Files', icon: FolderTree },
          { id: 'apps' as const, label: 'Apps', icon: Cpu },
          { id: 'scheduler' as const, label: 'Scheduler', icon: CalendarClock },
          { id: 'memory' as const, label: 'Memory', icon: Brain },
          { id: 'logs' as const, label: 'Activity Log', icon: Activity },
        ].map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => setSubTab(id)}
            className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-[11px] font-medium transition ${
              subTab === id
                ? 'border border-cyan-400/45 bg-cyan-500/20 text-cyan-100'
                : 'border border-transparent text-slate-400 hover:text-slate-100'
            }`}
          >
            <Icon className="h-3.5 w-3.5 text-cyan-400" />
            <span>{label}</span>
          </button>
        ))}
      </div>

      {subTab === 'center' ? (
        <AutomationCenterPanel
          tasks={props.tasks}
          busy={props.busy}
          onCreateTask={props.onCreateTask}
          onApprove={props.onApproveTask}
          onReject={props.onRejectTask}
          onPause={props.onPauseTask}
          onResume={props.onResumeTask}
          onCancel={props.onCancelTask}
        />
      ) : null}

      {subTab === 'workflows' ? (
        <WorkflowBuilderPanel
          workflows={props.workflows}
          busy={props.busy}
          onCreate={props.onCreateWorkflow}
          onToggleEnabled={props.onToggleWorkflow}
          onRun={props.onRunWorkflow}
          onDelete={props.onDeleteWorkflow}
        />
      ) : null}

      {subTab === 'files' ? (
        <FileManagerPanel
          workspaces={props.workspaces}
          searchResults={props.fileResults}
          duplicates={props.duplicates}
          organizePreview={props.organizePreview}
          busy={props.busy}
          onSearch={props.onSearchFiles}
          onFindDuplicates={props.onFindDuplicates}
          onPreviewOrganize={props.onPreviewOrganize}
          onApplyOrganize={props.onApplyOrganize}
          onAddWorkspace={props.onAddWorkspace}
        />
      ) : null}

      {subTab === 'apps' ? (
        <AppManagerPanel
          processes={props.processes}
          installedApps={props.installedApps}
          profiles={props.profiles}
          busy={props.busy}
          onRefresh={props.onRefreshApps}
          onLaunchApp={props.onLaunchApp}
          onCloseApp={props.onCloseApp}
          onLaunchProfile={props.onLaunchProfile}
        />
      ) : null}

      {subTab === 'scheduler' ? (
        <SchedulerPanel
          tasks={props.schedules}
          busy={props.busy}
          onCreate={props.onCreateSchedule}
          onTogglePause={props.onToggleSchedule}
          onRunNow={props.onRunScheduleNow}
          onDelete={props.onDeleteSchedule}
        />
      ) : null}

      {subTab === 'memory' ? (
        <MemoryManagerPanel
          items={props.memoryItems}
          categories={props.memoryCategories}
          clipboardEnabled={props.clipboardEnabled}
          clipboardResult={props.clipboardResult}
          busy={props.busy}
          onSearch={props.onSearchMemory}
          onAdd={props.onAddMemory}
          onDelete={props.onDeleteMemory}
          onToggleClipboard={props.onToggleClipboard}
          onProcessClipboard={props.onProcessClipboard}
        />
      ) : null}

      {subTab === 'logs' ? <ActivityLogPanel logs={props.logs} /> : null}
    </section>
  )
}
