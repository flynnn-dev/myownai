import { useState, type FormEvent } from 'react'
import {
  Activity,
  AlertTriangle,
  AppWindow,
  Check,
  CheckCircle2,
  Clock,
  Cpu,
  History,
  Loader2,
  OctagonAlert,
  Pause,
  Play,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  Trash2,
  Wifi,
  WifiOff,
  X,
  XCircle,
} from 'lucide-react'
import type {
  ActiveWindowInfo,
  AgentStatus,
  AgentTask,
  AgentTaskStep,
  RecoveryNotice,
} from '../types/flynn'

interface AutonomousTaskCenterProps {
  tasks: AgentTask[]
  selectedTaskId: number | null
  wsConnected: boolean
  activeWindow: ActiveWindowInfo | null
  planning: boolean
  busy: boolean
  recoveryNotice: RecoveryNotice | null
  onSelectTask: (id: number) => void
  onPlanGoal: (goal: string) => void
  onOpenApproval: (task: AgentTask) => void
  onStartTask: (id: number) => void
  onRejectTask: (id: number) => void
  onPauseTask: (id: number) => void
  onResumeTask: (id: number) => void
  onStopTask: (id: number) => void
  onClearHistory: () => void
  onDismissRecovery: () => void
}

const GOAL_PRESETS = [
  'Open Notepad, write my project notes, save them on my desktop, and verify that the file exists.',
  'Observe and summarize my current desktop screen.',
]

const STATUS_BADGE: Record<AgentStatus, { label: string; cls: string }> = {
  PENDING: { label: 'Approved · Pending', cls: 'border-cyan-400/40 bg-cyan-500/15 text-cyan-200' },
  PLANNING: { label: 'Planning', cls: 'border-blue-400/40 bg-blue-500/15 text-blue-200 animate-pulse' },
  WAITING_APPROVAL: {
    label: 'Waiting Approval',
    cls: 'border-amber-400/45 bg-amber-500/15 text-amber-200',
  },
  EXECUTING: {
    label: 'Executing',
    cls: 'border-cyan-400/60 bg-cyan-500/25 text-cyan-100 animate-pulse',
  },
  VERIFYING: {
    label: 'Verifying',
    cls: 'border-sky-400/60 bg-sky-500/20 text-sky-100 animate-pulse',
  },
  COMPLETED: {
    label: 'Completed',
    cls: 'border-emerald-400/45 bg-emerald-500/15 text-emerald-200',
  },
  FAILED: { label: 'Failed', cls: 'border-rose-500/45 bg-rose-500/15 text-rose-200' },
  CANCELLED: { label: 'Cancelled', cls: 'border-slate-600/50 bg-slate-800/70 text-slate-400' },
}

const RISK_TAG: Record<1 | 2 | 3, { label: string; cls: string }> = {
  1: { label: 'L1 Low', cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30' },
  2: { label: 'L2 Mod', cls: 'bg-amber-500/15 text-amber-300 border-amber-500/30' },
  3: { label: 'L3 High', cls: 'bg-rose-500/20 text-rose-300 border-rose-500/40' },
}

function StepIcon({ status }: { status: AgentTaskStep['status'] }) {
  switch (status) {
    case 'COMPLETED':
      return <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
    case 'EXECUTING':
    case 'VERIFYING':
      return <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-cyan-400" />
    case 'FAILED':
      return <XCircle className="h-3.5 w-3.5 shrink-0 text-rose-400" />
    case 'CANCELLED':
      return <X className="h-3.5 w-3.5 shrink-0 text-slate-500" />
    default:
      return <Clock className="h-3.5 w-3.5 shrink-0 text-slate-400" />
  }
}

export function AutonomousTaskCenter({
  tasks,
  selectedTaskId,
  wsConnected,
  activeWindow,
  planning,
  busy,
  recoveryNotice,
  onSelectTask,
  onPlanGoal,
  onOpenApproval,
  onStartTask,
  onRejectTask,
  onPauseTask,
  onResumeTask,
  onStopTask,
  onClearHistory,
  onDismissRecovery,
}: AutonomousTaskCenterProps) {
  const [goalInput, setGoalInput] = useState('')
  const [subTab, setSubTab] = useState<'timeline' | 'logs' | 'history'>('timeline')

  const activeTask =
    tasks.find((t) => t.id === selectedTaskId) ??
    tasks.find((t) => ['EXECUTING', 'VERIFYING', 'WAITING_APPROVAL', 'PENDING'].includes(t.status)) ??
    tasks[0] ??
    null

  const isRunning = Boolean(activeTask && ['EXECUTING', 'VERIFYING'].includes(activeTask.status))
  const clearableCount = tasks.filter((t) =>
    ['COMPLETED', 'FAILED', 'CANCELLED'].includes(t.status),
  ).length

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    const clean = goalInput.trim()
    if (!clean || planning) return
    setGoalInput('')
    onPlanGoal(clean)
  }

  return (
    <section className="flynn-panel flex flex-col gap-3 rounded-2xl p-4">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Cpu className="h-4 w-4 text-cyan-400" />
          <h2 className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-200">
            Autonomous Task Center
          </h2>
          <span
            className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium ${
              wsConnected
                ? 'border-emerald-400/30 bg-emerald-500/10 text-emerald-300'
                : 'border-slate-700 bg-slate-900 text-slate-400'
            }`}
            title={wsConnected ? 'WebSocket live progress stream active' : 'Polling fallback active'}
          >
            {wsConnected ? <Wifi className="h-2.5 w-2.5" /> : <WifiOff className="h-2.5 w-2.5" />}
            {wsConnected ? 'Live WS' : 'Sync'}
          </span>
        </div>

        {/* Current Application Indicator */}
        <div className="flex items-center gap-2">
          <span
            className="inline-flex max-w-[200px] items-center gap-1.5 truncate rounded-lg border border-cyan-500/20 bg-slate-950/75 px-2 py-1 text-[10px] text-slate-300"
            title={activeWindow ? `${activeWindow.title} (${activeWindow.process || ''})` : 'Desktop'}
          >
            <AppWindow className="h-3 w-3 shrink-0 text-cyan-400" />
            <span className="truncate">
              {activeTask && isRunning && activeTask.current_app
                ? activeTask.current_app
                : activeWindow?.process || activeWindow?.title || 'Desktop'}
            </span>
          </span>

          {clearableCount > 0 ? (
            <button
              type="button"
              onClick={onClearHistory}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700/70 bg-slate-900/70 px-2 py-1 text-[10px] text-slate-400 hover:border-rose-400/40 hover:text-rose-300"
              title="Clear finished autonomous tasks"
            >
              <Trash2 className="h-3 w-3" />
            </button>
          ) : null}
        </div>
      </div>

      {/* Autonomous Goal Planner Form */}
      <form onSubmit={handleSubmit} className="flex gap-2">
        <input
          value={goalInput}
          onChange={(e) => setGoalInput(e.target.value)}
          placeholder="Give FLYNN a multi-step desktop or browser goal..."
          className="flex-1 rounded-xl border border-cyan-500/25 bg-slate-950/90 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-cyan-400"
        />
        <button
          type="submit"
          disabled={planning || !goalInput.trim()}
          className="flynn-btn-primary inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold text-white disabled:cursor-not-allowed disabled:opacity-45"
        >
          {planning ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
          {planning ? 'Planning...' : 'Plan Task'}
        </button>
      </form>

      {!activeTask ? (
        <div className="space-y-2 rounded-xl border border-dashed border-cyan-500/20 bg-slate-950/45 p-4 text-center">
          <p className="text-xs text-slate-400">
            No autonomous tasks yet. Try a multi-step goal:
          </p>
          <div className="flex flex-wrap justify-center gap-1.5">
            {GOAL_PRESETS.map((preset) => (
              <button
                key={preset}
                type="button"
                onClick={() => setGoalInput(preset)}
                className="rounded-lg border border-cyan-500/20 bg-slate-900/80 px-2.5 py-1 text-left text-[11px] text-cyan-200/90 hover:border-cyan-400/50 hover:bg-cyan-500/10"
              >
                {preset}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <>
          {/* Recovery Notification */}
          {recoveryNotice && recoveryNotice.task_id === activeTask.id ? (
            <div className="flex items-start justify-between gap-2 rounded-xl border border-amber-400/45 bg-amber-500/15 px-3 py-2 text-[11px] text-amber-100">
              <div className="flex items-start gap-2">
                <RotateCcw className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-300" />
                <span>
                  <strong>Self-Correction ({recoveryNotice.attempt}/{recoveryNotice.max_retries}):</strong>{' '}
                  {recoveryNotice.note}
                </span>
              </div>
              <button type="button" onClick={onDismissRecovery} className="rounded p-0.5 hover:bg-black/20">
                <X className="h-3 w-3" />
              </button>
            </div>
          ) : null}

          {/* Active Task Card */}
          <div className="rounded-xl border border-cyan-500/25 bg-slate-950/80 p-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-mono-tech text-[10px] text-slate-500">
                    TASK #{activeTask.id}
                  </span>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                      (STATUS_BADGE[activeTask.status] ?? STATUS_BADGE.PENDING).cls
                    }`}
                  >
                    {activeTask.paused
                      ? 'Paused'
                      : (STATUS_BADGE[activeTask.status] ?? STATUS_BADGE.PENDING).label}
                  </span>
                  <span
                    className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${
                      RISK_TAG[activeTask.approval_level]?.cls ?? RISK_TAG[1].cls
                    }`}
                  >
                    {RISK_TAG[activeTask.approval_level]?.label ?? 'L1 Low'}
                  </span>
                </div>
                <p className="mt-1 text-xs font-medium text-slate-100">
                  {activeTask.goal || activeTask.instruction}
                </p>
              </div>

              <div className="text-right font-mono-tech">
                <div className="text-sm font-bold text-cyan-200">{activeTask.progress_percent}%</div>
                <div className="text-[10px] text-slate-400">
                  Step {Math.min(activeTask.current_step_index, activeTask.total_steps)}/{activeTask.total_steps}
                </div>
              </div>
            </div>

            {/* Progress Bar */}
            <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
              <div
                className={`h-full transition-all duration-300 ${
                  activeTask.status === 'FAILED'
                    ? 'bg-rose-500'
                    : activeTask.status === 'COMPLETED'
                      ? 'bg-emerald-400'
                      : 'bg-gradient-to-r from-cyan-400 to-blue-500'
                }`}
                style={{ width: `${activeTask.progress_percent}%` }}
              />
            </div>

            {/* Action Buttons */}
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {activeTask.status === 'WAITING_APPROVAL' ? (
                <>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onOpenApproval(activeTask)}
                    className="flynn-btn-primary inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold text-white"
                  >
                    {activeTask.requires_confirmation ? (
                      <ShieldAlert className="h-3.5 w-3.5" />
                    ) : (
                      <Check className="h-3.5 w-3.5" />
                    )}
                    Review & Approve
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onRejectTask(activeTask.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-300 hover:border-rose-400/50 hover:text-rose-200"
                  >
                    <X className="h-3.5 w-3.5" />
                    Reject
                  </button>
                </>
              ) : null}

              {activeTask.status === 'PENDING' ? (
                <>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onStartTask(activeTask.id)}
                    className="flynn-btn-primary inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold text-white"
                  >
                    <Play className="h-3.5 w-3.5" />
                    Start Execution
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onRejectTask(activeTask.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-300 hover:border-rose-400/50 hover:text-rose-200"
                  >
                    Cancel
                  </button>
                </>
              ) : null}

              {isRunning ? (
                <>
                  {activeTask.paused ? (
                    <button
                      type="button"
                      onClick={() => onResumeTask(activeTask.id)}
                      className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-cyan-400/50 bg-cyan-500/20 px-3 py-1.5 text-xs font-semibold text-cyan-100 hover:bg-cyan-500/30"
                    >
                      <Play className="h-3.5 w-3.5" />
                      Resume
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => onPauseTask(activeTask.id)}
                      className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-amber-400/40 bg-amber-500/15 px-3 py-1.5 text-xs font-semibold text-amber-200 hover:bg-amber-500/25"
                    >
                      <Pause className="h-3.5 w-3.5" />
                      Pause
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => onStopTask(activeTask.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500"
                  >
                    <OctagonAlert className="h-3.5 w-3.5" />
                    Stop
                  </button>
                </>
              ) : null}
            </div>

            {activeTask.error ? (
              <div className="mt-2.5 flex items-start gap-1.5 rounded-lg border border-rose-500/35 bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-200">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" />
                <span>{activeTask.error}</span>
              </div>
            ) : null}
          </div>

          {/* Sub-tabs: Timeline / Live Activity Logs / Task History */}
          <div className="flex items-center gap-1 border-b border-cyan-500/15 text-[11px]">
            {[
              { id: 'timeline' as const, label: `Timeline (${activeTask.steps.length})`, icon: Clock },
              { id: 'logs' as const, label: `Activity Log (${activeTask.logs.length})`, icon: Activity },
              { id: 'history' as const, label: `History (${tasks.length})`, icon: History },
            ].map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => setSubTab(id)}
                className={`inline-flex items-center gap-1 border-b-2 px-2.5 py-1.5 font-medium transition ${
                  subTab === id
                    ? 'border-cyan-400 text-cyan-200'
                    : 'border-transparent text-slate-400 hover:text-slate-200'
                }`}
              >
                <Icon className="h-3 w-3" />
                {label}
              </button>
            ))}
          </div>

          {subTab === 'timeline' ? (
            <ol className="max-h-64 space-y-1.5 overflow-y-auto pr-1">
              {activeTask.steps.map((step) => (
                <li
                  key={step.id}
                  className={`rounded-lg border px-2.5 py-2 text-[11px] ${
                    step.status === 'FAILED'
                      ? 'border-rose-500/35 bg-rose-950/25'
                      : step.status === 'EXECUTING' || step.status === 'VERIFYING'
                        ? 'border-cyan-400/50 bg-cyan-950/30'
                        : step.status === 'COMPLETED'
                          ? 'border-emerald-500/25 bg-emerald-950/15'
                          : 'border-slate-800 bg-slate-950/60'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-start gap-2 min-w-0">
                      <div className="mt-0.5">
                        <StepIcon status={step.status} />
                      </div>
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono-tech text-[10px] text-slate-500">
                            {step.step_index}.
                          </span>
                          <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono-tech text-[10px] text-cyan-300">
                            {step.action_type}
                          </span>
                          <span className="font-medium text-slate-100">{step.description}</span>
                        </div>
                        {step.result ? (
                          <p className="mt-0.5 text-[10px] text-emerald-300/90">{step.result}</p>
                        ) : null}
                        {step.recovery_note ? (
                          <p className="mt-0.5 text-[10px] text-amber-300/90">
                            Recovery: {step.recovery_note}
                          </p>
                        ) : null}
                        {step.error ? (
                          <p className="mt-0.5 text-[10px] text-rose-300">{step.error}</p>
                        ) : null}
                      </div>
                    </div>

                    <div className="flex shrink-0 items-center gap-1">
                      {step.retry_count > 0 ? (
                        <span className="rounded bg-amber-500/15 px-1.5 py-0.5 font-mono-tech text-[9px] text-amber-300">
                          retry {step.retry_count}/{step.max_retries}
                        </span>
                      ) : null}
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[9px] ${
                          RISK_TAG[step.risk_level]?.cls ?? RISK_TAG[1].cls
                        }`}
                      >
                        {RISK_TAG[step.risk_level]?.label ?? 'L1'}
                      </span>
                    </div>
                  </div>
                </li>
              ))}
            </ol>
          ) : null}

          {subTab === 'logs' ? (
            <div className="max-h-64 space-y-1 overflow-y-auto pr-1 font-mono-tech text-[10px]">
              {activeTask.logs.length === 0 ? (
                <p className="py-4 text-center text-slate-500">No execution logs yet.</p>
              ) : (
                activeTask.logs.map((entry) => (
                  <div
                    key={entry.id}
                    className={`flex items-start gap-2 rounded border px-2 py-1.5 ${
                      entry.level === 'error'
                        ? 'border-rose-500/30 bg-rose-950/25 text-rose-200'
                        : entry.level === 'recovery' || entry.level === 'warn'
                          ? 'border-amber-500/30 bg-amber-950/20 text-amber-200'
                          : 'border-slate-800/80 bg-slate-950/60 text-slate-300'
                    }`}
                  >
                    <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 text-[9px] text-cyan-300">
                      {entry.phase}
                    </span>
                    <span className="flex-1 break-words">{entry.message}</span>
                    <span className="shrink-0 text-slate-500">
                      {new Date(entry.created_at).toLocaleTimeString()}
                    </span>
                  </div>
                ))
              )}
            </div>
          ) : null}

          {subTab === 'history' ? (
            <div className="max-h-64 space-y-1.5 overflow-y-auto pr-1">
              {tasks.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => {
                    onSelectTask(t.id)
                    setSubTab('timeline')
                  }}
                  className={`flex w-full items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-left text-[11px] transition ${
                    t.id === activeTask.id
                      ? 'border-cyan-400/50 bg-cyan-500/15'
                      : 'border-slate-800 bg-slate-950/60 hover:border-cyan-500/30'
                  }`}
                >
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-medium text-slate-100">
                      #{t.id} · {t.goal || t.instruction}
                    </div>
                    <div className="text-[10px] text-slate-400 font-mono-tech">
                      {t.steps.length} steps · {t.progress_percent}%
                    </div>
                  </div>
                  <span
                    className={`shrink-0 rounded-full border px-2 py-0.5 text-[9px] font-semibold ${
                      (STATUS_BADGE[t.status] ?? STATUS_BADGE.PENDING).cls
                    }`}
                  >
                    {t.status}
                  </span>
                </button>
              ))}
            </div>
          ) : null}
        </>
      )}
    </section>
  )
}
