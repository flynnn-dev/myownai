import { useState } from 'react'
import { AlertTriangle, CheckCircle2, ShieldAlert, ShieldCheck, X } from 'lucide-react'
import type { AgentTask } from '../types/flynn'

interface ApprovalDialogProps {
  task: AgentTask | null
  busy: boolean
  onApproveAndStart: (taskId: number, approveHighRisk: boolean) => void
  onReject: (taskId: number) => void
  onClose: () => void
}

const RISK_STYLE: Record<1 | 2 | 3, { label: string; cls: string }> = {
  1: { label: 'Level 1 · Low Risk', cls: 'border-emerald-400/35 bg-emerald-500/10 text-emerald-300' },
  2: { label: 'Level 2 · Moderate Risk', cls: 'border-amber-400/40 bg-amber-500/15 text-amber-200' },
  3: { label: 'Level 3 · High Risk', cls: 'border-rose-400/50 bg-rose-500/15 text-rose-200' },
}

export function ApprovalDialog({
  task,
  busy,
  onApproveAndStart,
  onReject,
  onClose,
}: ApprovalDialogProps) {
  const [highRiskConfirmed, setHighRiskConfirmed] = useState(false)

  if (!task) return null

  const hasHighRisk = task.approval_level >= 3 || task.steps.some((s) => s.risk_level >= 3)
  const overallBadge = RISK_STYLE[task.approval_level] ?? RISK_STYLE[2]

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="flynn-panel flex max-h-[88vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-cyan-500/20 px-5 py-4">
          <div className="flex items-start gap-2.5">
            {hasHighRisk ? (
              <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-rose-400" />
            ) : (
              <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-cyan-400" />
            )}
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-semibold text-cyan-50">
                  Approve Autonomous Task #{task.id}
                </h2>
                <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${overallBadge.cls}`}>
                  {overallBadge.label}
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-300">{task.goal || task.instruction}</p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto p-5 text-xs">
          <div className="rounded-xl border border-cyan-500/20 bg-slate-950/70 px-3.5 py-2.5 text-slate-300">
            <strong className="text-cyan-200">Plan Summary:</strong> {task.summary}
            <p className="mt-1 text-[11px] text-slate-400">
              Approvals are cryptographically bound to the exact parameters shown below. Any parameter change
              invalidates approval automatically.
            </p>
          </div>

          <div className="space-y-2">
            {task.steps.map((step) => {
              const r = RISK_STYLE[step.risk_level] ?? RISK_STYLE[1]
              return (
                <div
                  key={step.id}
                  className={`rounded-xl border p-3 ${
                    step.risk_level >= 3
                      ? 'border-rose-500/40 bg-rose-950/20'
                      : 'border-slate-800 bg-slate-950/80'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono-tech text-[11px] text-slate-400">
                        Step {step.step_index}
                      </span>
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono-tech text-[10px] text-cyan-300">
                        {step.action_type}
                      </span>
                      <span className="font-semibold text-slate-100">{step.description}</span>
                    </div>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${r.cls}`}>
                      {r.label}
                    </span>
                  </div>

                  <p className="mt-1.5 text-[11px] text-slate-300">
                    <span className="text-slate-400">Consequence:</span> {step.consequence}
                  </p>
                  {step.expected_result ? (
                    <p className="mt-0.5 text-[11px] text-slate-400">
                      Expected: {step.expected_result}
                    </p>
                  ) : null}
                  {Object.keys(step.params || {}).length > 0 ? (
                    <pre className="mt-1.5 overflow-x-auto rounded-lg bg-black/40 px-2.5 py-1.5 font-mono-tech text-[10px] text-cyan-200/90">
                      {JSON.stringify(step.params)}
                    </pre>
                  ) : null}
                </div>
              )
            })}
          </div>

          {hasHighRisk ? (
            <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-rose-500/45 bg-rose-950/35 p-3 text-xs text-rose-100">
              <input
                type="checkbox"
                checked={highRiskConfirmed}
                onChange={(e) => setHighRiskConfirmed(e.target.checked)}
                className="mt-0.5 h-4 w-4 accent-rose-500"
              />
              <div>
                <div className="flex items-center gap-1.5 font-semibold text-rose-200">
                  <AlertTriangle className="h-4 w-4 text-rose-400" />
                  Separate Level 3 High-Risk Confirmation Required
                </div>
                <p className="mt-0.5 text-[11px] text-rose-200/85">
                  I have reviewed all Level 3 steps above (such as form submission or destructive shortcuts)
                  and explicitly authorize FLYNN to execute them with these exact parameters.
                </p>
              </div>
            </label>
          ) : null}
        </div>

        <div className="flex items-center justify-between gap-2 border-t border-cyan-500/15 bg-slate-950/75 px-5 py-3">
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setHighRiskConfirmed(false)
              onReject(task.id)
            }}
            className="rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-medium text-slate-300 hover:border-rose-400/50 hover:text-rose-200"
          >
            Reject Plan
          </button>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-slate-700 px-3.5 py-2 text-xs text-slate-300 hover:bg-slate-900"
            >
              Review Later
            </button>
            <button
              type="button"
              disabled={busy || (hasHighRisk && !highRiskConfirmed)}
              onClick={() => {
                onApproveAndStart(task.id, highRiskConfirmed)
                setHighRiskConfirmed(false)
              }}
              className="flynn-btn-primary inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold text-white disabled:cursor-not-allowed disabled:opacity-45"
            >
              <CheckCircle2 className="h-4 w-4" />
              Approve & Execute
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
