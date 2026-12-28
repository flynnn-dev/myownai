import { useState, type FormEvent } from 'react'
import { CheckCircle2, Loader2, Pause, Play, Sparkles, Square, XCircle } from 'lucide-react'
import type { AutomationTask } from '../types/flynn'

interface AutomationCenterPanelProps {
  tasks: AutomationTask[]
  busy: boolean
  onCreateTask: (instruction: string) => void
  onApprove: (taskId: number, approveHighRisk: boolean) => void
  onReject: (taskId: number) => void
  onPause: (taskId: number) => void
  onResume: (taskId: number) => void
  onCancel: (taskId: number) => void
}

const PRESETS = [
  'Organize my Downloads folder into separate folders for images, videos, documents, and installers.',
  'Find all PDF files in my Downloads folder.',
  'Check which applications are consuming the most RAM.',
]

const RISK_STYLE: Record<string, string> = {
  LOW: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  MODERATE: 'border-amber-500/35 bg-amber-500/10 text-amber-200',
  HIGH: 'border-rose-500/45 bg-rose-500/15 text-rose-200',
}

export function AutomationCenterPanel({
  tasks,
  busy,
  onCreateTask,
  onApprove,
  onReject,
  onPause,
  onResume,
  onCancel,
}: AutomationCenterPanelProps) {
  const [instruction, setInstruction] = useState('')

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (!instruction.trim() || busy) return
    onCreateTask(instruction.trim())
    setInstruction('')
  }

  return (
    <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/75 p-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-cyan-400" />
          <span className="text-xs font-semibold uppercase tracking-[0.15em] text-cyan-200">
            Automation Center
          </span>
        </div>
        <span className="font-mono-tech text-[10px] text-slate-400">{tasks.length} task(s)</span>
      </div>

      <form onSubmit={handleSubmit} className="flex gap-2">
        <input
          value={instruction}
          onChange={(e) => setInstruction(e.target.value)}
          placeholder="Tell FLYNN what to organize, inspect, launch, or automate..."
          className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-cyan-400"
        />
        <button
          type="submit"
          disabled={busy || !instruction.trim()}
          className="flynn-btn-primary inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold text-white disabled:opacity-45"
        >
          {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
          Plan
        </button>
      </form>

      {tasks.length === 0 ? (
        <div className="flex flex-wrap gap-1.5">
          {PRESETS.map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => setInstruction(p)}
              className="rounded-lg border border-cyan-500/20 bg-slate-900/70 px-2.5 py-1 text-left text-[10px] text-cyan-200/85 hover:border-cyan-400/50"
            >
              {p}
            </button>
          ))}
        </div>
      ) : (
        <div className="max-h-96 space-y-2 overflow-y-auto pr-1">
          {tasks.map((t) => (
            <div key={t.id} className="space-y-2 rounded-xl border border-cyan-500/20 bg-slate-900/70 p-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono-tech text-[10px] text-slate-500">{t.task_uid}</span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${RISK_STYLE[t.risk_level] || RISK_STYLE.HIGH}`}>
                      {t.risk_level}
                    </span>
                    <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 text-[10px] text-cyan-200">
                      {t.status}
                    </span>
                    <span className="font-mono-tech text-[10px] text-slate-400">{t.progress_percent}%</span>
                  </div>
                  <p className="mt-1 text-xs font-medium text-slate-100">{t.summary || t.instruction}</p>
                  {t.explanation ? <p className="text-[10px] text-slate-400">{t.explanation}</p> : null}
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  {t.status === 'AWAITING_APPROVAL' ? (
                    <>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => onApprove(t.id, t.risk_level === 'HIGH')}
                        className="flynn-btn-primary inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[10px] font-semibold text-white"
                      >
                        <Play className="h-3 w-3" />
                        Approve & Run
                      </button>
                      <button
                        type="button"
                        onClick={() => onReject(t.id)}
                        className="rounded-lg border border-slate-600 px-2 py-1 text-[10px] text-slate-300"
                      >
                        Reject
                      </button>
                    </>
                  ) : null}
                  {t.status === 'RUNNING' ? (
                    <button
                      type="button"
                      onClick={() => onPause(t.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-amber-400/40 bg-amber-500/10 px-2 py-1 text-[10px] text-amber-200"
                    >
                      <Pause className="h-3 w-3" />
                      Pause
                    </button>
                  ) : null}
                  {t.status === 'PAUSED' ? (
                    <button
                      type="button"
                      onClick={() => onResume(t.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-emerald-400/40 bg-emerald-500/10 px-2 py-1 text-[10px] text-emerald-200"
                    >
                      <Play className="h-3 w-3" />
                      Resume
                    </button>
                  ) : null}
                  {['RUNNING', 'PAUSED', 'AWAITING_APPROVAL'].includes(t.status) ? (
                    <button
                      type="button"
                      onClick={() => onCancel(t.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-500/35 bg-rose-500/10 px-2 py-1 text-[10px] text-rose-200"
                    >
                      <Square className="h-2.5 w-2.5" />
                      Cancel
                    </button>
                  ) : null}
                </div>
              </div>

              <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                <div
                  className="h-full bg-gradient-to-r from-cyan-500 to-blue-500 transition-all"
                  style={{ width: `${t.progress_percent}%` }}
                />
              </div>

              <ul className="space-y-1 text-[11px]">
                {t.steps.map((s) => (
                  <li key={s.index} className="flex items-center gap-2 text-slate-300">
                    {s.status === 'COMPLETED' ? (
                      <CheckCircle2 className="h-3 w-3 shrink-0 text-emerald-400" />
                    ) : s.status === 'FAILED' || s.status === 'INVALID' ? (
                      <XCircle className="h-3 w-3 shrink-0 text-rose-400" />
                    ) : (
                      <span className="h-2.5 w-2.5 shrink-0 rounded-full border border-cyan-400/50" />
                    )}
                    <span className="font-mono-tech text-[10px] text-cyan-300">{s.action_type}</span>
                    <span className="truncate">{s.description}</span>
                  </li>
                ))}
              </ul>
              {t.error ? <p className="text-[10px] text-rose-300">{t.error}</p> : null}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
