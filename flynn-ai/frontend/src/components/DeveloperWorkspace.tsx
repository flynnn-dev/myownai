import { useState } from 'react'
import { Code2, FileCode2, FlaskConical, GitBranch, Terminal } from 'lucide-react'
import { CodeEditorPanel } from './CodeEditorPanel'
import { DevAgentPanel } from './DevAgentPanel'
import { GitManagerPanel } from './GitManagerPanel'
import { ProjectManagerPanel } from './ProjectManagerPanel'
import { TerminalMonitorPanel } from './TerminalMonitorPanel'
import { TestingCenterPanel } from './TestingCenterPanel'
import type {
  CodeChangeItem,
  CodeReviewResult,
  DebugSession,
  DevCommandRecord,
  DevProject,
  DevTask,
  GitDiffResponse,
  GitStatusResponse,
  ProjectFileData,
  ProjectTreeNode,
  TestRunItem,
  ToolchainInfo,
} from '../types/flynn'

interface DeveloperWorkspaceProps {
  projects: DevProject[]
  selectedProjectId: number | null
  toolchain: ToolchainInfo | null
  tree: ProjectTreeNode[]
  recentChanges: CodeChangeItem[]
  activeFile: ProjectFileData | null
  searchResults: Array<{ rel_path: string; line: number; preview: string }>
  architectureSummary: string | null
  devTasks: DevTask[]
  commands: DevCommandRecord[]
  liveOutput: Record<string, string>
  pendingCmdApproval: { command: string; message: string; riskLevel: number } | null
  detectedFrameworks: string[]
  testResults: TestRunItem[]
  reviewResult: CodeReviewResult | null
  debugSessions: DebugSession[]
  gitStatus: GitStatusResponse | null
  gitDiff: GitDiffResponse | null
  busy: boolean
  onSelectProject: (id: number) => void
  onCreateProject: (p: {
    name: string
    stack: 'react-ts-tailwind' | 'python-fastapi' | 'node-express' | 'php-laravel' | 'blank'
    description: string
    initialize_git: boolean
  }) => void
  onRegisterProject: (path: string, name?: string) => void
  onAnalyzeProject: (id: number) => void
  onUnregisterProject: (id: number) => void
  onRefreshToolchain: () => void
  onSelectFile: (relPath: string) => void
  onSaveFile: (relPath: string, content: string) => void
  onCreateFile: (relPath: string, content: string) => void
  onCreateFolder: (relPath: string) => void
  onSearchCode: (query: string) => void
  onPlanTask: (objective: string) => void
  onApproveTask: (taskId: number, approveCommands: boolean) => void
  onCancelTask: (taskId: number) => void
  onRunReview: () => void
  onAnalyzeError: (errorText: string) => void
  onApplyDebugFix: (debugId: number) => void
  onRunCommand: (command: string, approved: boolean) => void
  onCancelCommand: (commandId: string) => void
  onDismissCmdApproval: () => void
  onRunTests: (scope: 'unit' | 'build' | 'all') => void
  onRefreshGit: () => void
  onLoadGitDiff: (staged: boolean) => void
  onGitCheckpoint: () => void
  onGitBranch: (name: string) => void
  onGitCommit: (msg: string, approved: boolean) => void
  onGitPush: (approved: boolean) => void
}

type DevSubTab = 'agent' | 'code' | 'terminal' | 'testing' | 'git'

export function DeveloperWorkspace(props: DeveloperWorkspaceProps) {
  const [subTab, setSubTab] = useState<DevSubTab>('agent')

  return (
    <section className="flynn-panel flex flex-col gap-3 rounded-2xl p-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Code2 className="h-4 w-4 text-cyan-400" />
          <h2 className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-200">
            Developer Workspace
          </h2>
        </div>
      </div>

      <ProjectManagerPanel
        projects={props.projects}
        selectedProjectId={props.selectedProjectId}
        toolchain={props.toolchain}
        busy={props.busy}
        onSelectProject={props.onSelectProject}
        onCreateProject={props.onCreateProject}
        onRegisterProject={props.onRegisterProject}
        onAnalyzeProject={props.onAnalyzeProject}
        onUnregisterProject={props.onUnregisterProject}
        onRefreshToolchain={props.onRefreshToolchain}
      />

      <div className="flex flex-wrap gap-1 border-b border-slate-800 pb-2">
        {[
          { id: 'agent' as const, label: 'Agent & Debug', icon: Code2 },
          { id: 'code' as const, label: 'Code & Diffs', icon: FileCode2 },
          { id: 'terminal' as const, label: 'Terminal', icon: Terminal },
          { id: 'testing' as const, label: 'Testing', icon: FlaskConical },
          { id: 'git' as const, label: 'Git', icon: GitBranch },
        ].map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => setSubTab(id)}
            className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[11px] font-medium transition ${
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

      {subTab === 'agent' ? (
        <DevAgentPanel
          tasks={props.devTasks}
          selectedProjectId={props.selectedProjectId}
          architectureSummary={props.architectureSummary}
          reviewResult={props.reviewResult}
          debugSessions={props.debugSessions}
          busy={props.busy}
          onPlanTask={props.onPlanTask}
          onApproveTask={props.onApproveTask}
          onCancelTask={props.onCancelTask}
          onRunReview={props.onRunReview}
          onAnalyzeError={props.onAnalyzeError}
          onApplyDebugFix={props.onApplyDebugFix}
        />
      ) : null}

      {subTab === 'code' ? (
        <CodeEditorPanel
          tree={props.tree}
          recentChanges={props.recentChanges}
          activeFile={props.activeFile}
          searchResults={props.searchResults}
          busy={props.busy}
          onSelectFile={props.onSelectFile}
          onSaveFile={props.onSaveFile}
          onCreateFile={props.onCreateFile}
          onCreateFolder={props.onCreateFolder}
          onSearchCode={props.onSearchCode}
        />
      ) : null}

      {subTab === 'terminal' ? (
        <TerminalMonitorPanel
          commands={props.commands}
          liveOutput={props.liveOutput}
          busy={props.busy}
          pendingApproval={props.pendingCmdApproval}
          onRunCommand={props.onRunCommand}
          onCancelCommand={props.onCancelCommand}
          onDismissApproval={props.onDismissCmdApproval}
        />
      ) : null}

      {subTab === 'testing' ? (
        <TestingCenterPanel
          detectedFrameworks={props.detectedFrameworks}
          results={props.testResults}
          busy={props.busy}
          onRunTests={props.onRunTests}
        />
      ) : null}

      {subTab === 'git' ? (
        <GitManagerPanel
          status={props.gitStatus}
          diff={props.gitDiff}
          busy={props.busy}
          onRefresh={props.onRefreshGit}
          onLoadDiff={props.onLoadGitDiff}
          onCheckpoint={props.onGitCheckpoint}
          onCreateBranch={props.onGitBranch}
          onCommit={props.onGitCommit}
          onPush={props.onGitPush}
        />
      ) : null}
    </section>
  )
}
