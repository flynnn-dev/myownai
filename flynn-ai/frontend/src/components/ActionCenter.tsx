import { useState } from 'react'
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Clock,
  Loader2,
  OctagonAlert,
  Play,
  ShieldAlert,
  TerminalSquare,
  Trash2,
  X,
  XCircle,
} from 'lucide-react'
import type { TaskAction, TaskItem, TaskStatus } from '../types/flynn'

interface ActionCenterProps {
  tasks: TaskItem[]
  executorBusy: boolean
  activeActionLabel: string | null
  busyTaskId: number | null
  onApproveAndRun: (taskId: number, confirmDestructive: boolean) => void
  onExecute: (taskId: number) => void
  onReject: (taskId: number) => void
  onEmergencyStop: () => void
  onClearHistory: () => void
}

const STATUS_BADGE: Record<TaskStatus, { label: string; cls: string }> = {
  pending_approval: {
    label: 'Awaiting Approval',
    cls: 'border-amber-400/40 bg-amber-500/15 text-amber-200',
  },
  invalid: {
    label: 'Blocked / Invalid',
    cls: 'border-rose-400/40 bg-rose-500/15 text-rose-200',
  },
  approved: {
    label: 'Approved',
    cls: 'border-cyan-400/40 bg-cyan-500/15 text-cyan-200',
  },
  running: {
    label: 'Executing',
    cls: 'border-cyan-400/60 bg-cyan-500/25 text-cyan-100 animate-pulse',
  },
  completed: {
    label: 'Completed',
    cls: 'border-emerald-400/40 bg-emerald-500/15 text-emerald-200',
  },
  failed: {
    label: 'Failed',
    cls: 'border-rose-500/40 bg-rose-500/15 text-rose-200',
  },
  rejected: {
    label: 'Rejected',
    cls: 'border-slate-600/50 bg-slate-800/70 text-slate-400',
  },
  stopped: {
    label: 'Stopped',
    cls: 'border-orange-400/40 bg-orange-500/15 text-orange-200',
  },
}

function ActionStepIcon({ status }: { status: TaskAction['status'] }) {
  switch (status) {
    case 'completed':
      return <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
    case 'running':
      return <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-cyan-400" />
    case 'failed':
    case 'invalid':
      return <XCircle className="h-3.5 w-3.5 shrink-0 text-rose-400" />
    case 'stopped':
      return <OctagonAlert className="h-3.5 w-3.5 shrink-0 text-orange-400" />
    case 'cancelled':
      return <X className="h-3.5 w-3.5 shrink-0 text-slate-500" />
    default:
      return <Clock className="h-3.5 w-3.5 shrink-0 text-slate-400" />
  }
}

export function ActionCenter({
  tasks,
  executorBusy,
  activeActionLabel,
  busyTaskId,
  onApproveAndRun,
  onExecute,
  onReject,
  onEmergencyStop,
  onClearHistory,
}: ActionCenterProps) {
  const [confirmedIds, setConfirmedIds] = useState<Record<number, boolean>>({})
  const clearableCount = tasks.filter((t) => t.status !== 'running' && t.status !== 'approved').length

  const toggleConfirm = (id: number) => {
    setConfirmedIds((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  return (
    <section className="flynn-panel flex flex-col gap-3 rounded-2xl p-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <TerminalSquare className="h-4 w-4 text-cyan-400" />
          <h2 className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-200">
            Action Center
          </h2>
          {tasks.some((t) => t.status === 'pending_approval') ? (
            <span className="rounded-full bg-amber-500/20 px-2 py-0.5 text-[10px] font-semibold text-amber-300">
              {tasks.filter((t) => t.status === 'pending_approval').length} pending
            </span>
          ) : null}
        </div>

        {clearableCount > 0 ? (
          <button
            type="button"
            onClick={onClearHistory}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700/70 bg-slate-900/70 px-2 py-1 text-[11px] text-slate-400 transition hover:border-rose-400/40 hover:text-rose-300"
            title="Clear finished action history"
          >
            <Trash2 className="h-3 w-3" />
            Clear
          </button>
        ) : null}
      </div>

      {executorBusy ? (
        <div className="flex items-center justify-between gap-2 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-3 py-2 text-xs text-cyan-100">
          <div className="flex items-center gap-2 min-w-0">
            <Loader2 className="h-4 w-4 shrink-0 animate-spin text-cyan-300" />
            <span className="truncate">{activeActionLabel || 'Executing approved actions...'}</span>
          </div>
          <button
            type="button"
            onClick={onEmergencyStop}
            className="shrink-0 rounded-lg bg-rose-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-rose-500"
          >
            Stop
          </button>
        </div>
      ) : null}

      {tasks.length === 0 ? (
        <div className="rounded-xl border border-dashed border-cyan-500/20 bg-slate-950/40 px-4 py-6 text-center">
          <p className="text-xs text-slate-400">
            No computer actions proposed yet.
          </p>
          <p className="mt-1 text-[11px] text-slate-500">
            Ask FLYNN to open Notepad, Calculator, Chrome, Paint, File Explorer, type text, or control the desktop.
            Every plan waits here for your approval.
          </p>
        </div>
      ) : (
        <div className="flex max-h-[370px] flex-col gap-2.5 overflow-y-auto pr-1">
          {tasks.map((task) => {
            const badge = STATUS_BADGE[task.status] ?? STATUS_BADGE.pending_approval
            const isBusy = busyTaskId === task.id
            const destructiveConfirmed = Boolean(confirmedIds[task.id])

            return (
              <div
                key={task.id}
                className={`rounded-xl border p-3 transition ${
                  task.status === 'pending_approval'
                    ? 'border-amber-400/40 bg-slate-950/90 shadow-[0_0_20px_-10px_rgba(251,191,36,0.4)]'
                    : task.status === 'running'
                      ? 'border-cyan-400/50 bg-slate-950/90'
                      : 'border-slate-800/80 bg-slate-950/65'
                }`}
              >
                {/* Task Header */}
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono-tech text-[10px] text-slate-500">#{task.id}</span>
                      <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${badge.cls}`}>
                        {badge.label}
                      </span>
                      {task.requires_confirmation ? (
                        <span className="inline-flex items-center gap-1 rounded-full border border-rose-400/40 bg-rose-500/15 px-2 py-0.5 text-[10px] font-medium text-rose-200">
                          <ShieldAlert className="h-3 w-3" />
                          Destructive Risk
                        </span>
                      ) : null}
                    </div>
                    <p className="mt-1 text-xs font-medium text-slate-100 line-clamp-2" title={task.instruction}>
                      {task.instruction}
                    </p>
                  </div>
                </div>

                {/* Action Steps */}
                <ol className="mt-2.5 space-y-1.5">
                  {task.actions.map((act) => (
                    <li
                      key={act.id}
                      className={`rounded-lg border px-2.5 py-1.5 text-[11px] ${
                        !act.valid || act.status === 'failed'
                          ? 'border-rose-500/30 bg-rose-950/25'
                          : act.status === 'running'
                            ? 'border-cyan-400/40 bg-cyan-950/30'
                            : 'border-slate-800/80 bg-slate-900/55'
                      }`}
                    >
                      <div className="flex items-start gap-2">
                        <div className="mt-0.5">
                          <ActionStepIcon status={act.status} />
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono-tech text-[10px] text-cyan-300">
                              {act.type}
                            </span>
                            <span className="font-medium text-slate-200">{act.description}</span>
                            {act.risk === 'destructive' ? (
                              <span className="rounded bg-rose-500/20 px-1 text-[10px] text-rose-300">
                                risky
                              </span>
                            ) : null}
                          </div>

                          {Object.keys(act.params || {}).length > 0 ? (
                            <p className="mt-0.5 truncate font-mono-tech text-[10px] text-slate-400">
                              {JSON.stringify(act.params)}
                            </p>
                          ) : null}

                          {act.validation_error ? (
                            <p className="mt-1 text-[11px] text-rose-300">
                              Blocked: {act.validation_error}
                            </p>
                          ) : null}
                          {act.result ? (
                            <p className="mt-1 text-[11px] text-emerald-300/90">{act.result}</p>
                          ) : null}
                          {act.error ? (
                            <p className="mt-1 text-[11px] text-rose-300">{act.error}</p>
                          ) : null}
                        </div>
                      </div>
                    </li>
                  ))}
                </ol>

                {task.error ? (
                  <div className="mt-2 flex items-start gap-1.5 rounded-lg border border-rose-500/35 bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-200">
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" />
                    <span>{task.error}</span>
                  </div>
                ) : null}

                {/* Controls */}
                {task.status === 'pending_approval' ? (
                  <div className="mt-2.5 space-y-2 border-t border-slate-800/80 pt-2.5">
                    {task.requires_confirmation ? (
                      <label className="flex cursor-pointer items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-950/30 px-2.5 py-1.5 text-[11px] text-rose-200">
                        <input
                          type="checkbox"
                          checked={destructiveConfirmed}
                          onChange={() => toggleConfirm(task.id)}
                          className="mt-0.5 accent-rose-500"
                        />
                        <span>Confirm potentially destructive keyboard/system step(s)</span>
                      </label>
                    ) : null}
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        disabled={
                          isBusy ||
                          executorBusy ||
                          (task.requires_confirmation && !destructiveConfirmed)
                        }
                        onClick={() => onApproveAndRun(task.id, destructiveConfirmed)}
                        className="flynn-btn-primary inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold text-white transition disabled:cursor-not-allowed disabled:opacity-45"
                      >
                        {isBusy ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Check className="h-3.5 w-3.5" />
                        )}
                        Approve & Run
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => onReject(task.id)}
                        className="inline-flex items-center justify-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:border-rose-400/50 hover:text-rose-200 disabled:opacity-45"
                      >
                        <X className="h-3.5 w-3.5" />
                        Reject
                      </button>
                    </div>
                  </div>
                ) : null}

                {task.status === 'approved' ? (
                  <div className="mt-2.5 flex items-center gap-2 border-t border-slate-800/80 pt-2.5">
                    <button
                      type="button"
                      disabled={isBusy || executorBusy}
                      onClick={() => onExecute(task.id)}
                      className="flynn-btn-primary inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-45"
                    >
                      <Play className="h-3.5 w-3.5" />
                      Execute
                    </button>
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => onReject(task.id)}
                      className="inline-flex items-center justify-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-300 hover:border-rose-400/50 hover:text-rose-200"
                    >
                      <X className="h-3.5 w-3.5" />
                      Reject
                    </button>
                  </div>
                ) : null}
              </div>
            )
          })}
        </div>
      )}
    </section>
  )
}
