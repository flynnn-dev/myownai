import { useState, type FormEvent } from 'react'
import { Bug, CheckCircle2, Code2, Loader2, Play, ShieldAlert, Sparkles, XCircle } from 'lucide-react'
import type { CodeReviewResult, DebugSession, DevTask } from '../types/flynn'

interface DevAgentPanelProps {
  tasks: DevTask[]
  selectedProjectId: number | null
  architectureSummary: string | null
  reviewResult: CodeReviewResult | null
  debugSessions: DebugSession[]
  busy: boolean
  onPlanTask: (objective: string) => void
  onApproveTask: (taskId: number, approveCommands: boolean) => void
  onCancelTask: (taskId: number) => void
  onRunReview: () => void
  onAnalyzeError: (errorText: string) => void
  onApplyDebugFix: (debugId: number) => void
}

const PRESETS = [
  'Create a React and TypeScript portfolio project with Tailwind CSS. Build a professional homepage, projects section, skills section and contact section. Run the project and fix any build errors.',
  'Create a Laravel and React attendance management system skeleton with clean architecture.',
]

const SEV_STYLE: Record<string, string> = {
  CRITICAL: 'border-rose-500/50 bg-rose-500/20 text-rose-200',
  HIGH: 'border-orange-500/45 bg-orange-500/15 text-orange-200',
  MEDIUM: 'border-amber-500/40 bg-amber-500/15 text-amber-200',
  LOW: 'border-cyan-500/35 bg-cyan-500/15 text-cyan-200',
  INFORMATIONAL: 'border-slate-700 bg-slate-800 text-slate-300',
}

export function DevAgentPanel({
  tasks,
  selectedProjectId,
  architectureSummary,
  reviewResult,
  debugSessions,
  busy,
  onPlanTask,
  onApproveTask,
  onCancelTask,
  onRunReview,
  onAnalyzeError,
  onApplyDebugFix,
}: DevAgentPanelProps) {
  const [objective, setObjective] = useState('')
  const [approveCmds, setApproveCmds] = useState(true)
  const [errorInput, setErrorInput] = useState('')
  const active = tasks[0] ?? null

  const handlePlan = (e: FormEvent) => {
    e.preventDefault()
    if (!objective.trim() || busy) return
    onPlanTask(objective.trim())
    setObjective('')
  }

  const handleDebug = (e: FormEvent) => {
    e.preventDefault()
    if (!errorInput.trim() || busy) return
    onAnalyzeError(errorInput.trim())
    setErrorInput('')
  }

  return (
    <div className="space-y-3">
      {/* Architecture summary */}
      {architectureSummary ? (
        <div className="rounded-xl border border-cyan-500/20 bg-slate-900/50 px-3 py-2 text-[11px] text-slate-300">
          <span className="mr-1.5 font-semibold text-cyan-300">Architecture:</span>
          {architectureSummary}
        </div>
      ) : null}

      {/* Engineering task composer */}
      <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/75 p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Code2 className="h-4 w-4 text-cyan-400" />
            <span className="text-xs font-semibold uppercase tracking-[0.15em] text-cyan-200">
              Engineering Agent
            </span>
          </div>
          {selectedProjectId ? (
            <button
              type="button"
              disabled={busy}
              onClick={onRunReview}
              className="inline-flex items-center gap-1 rounded-lg border border-blue-400/35 bg-blue-500/15 px-2 py-1 text-[10px] font-medium text-blue-100 hover:bg-blue-500/25"
            >
              <ShieldAlert className="h-3 w-3" />
              Code Review
            </button>
          ) : null}
        </div>

        <form onSubmit={handlePlan} className="flex gap-2">
          <input
            value={objective}
            onChange={(e) => setObjective(e.target.value)}
            placeholder="Describe a project to scaffold or feature to build..."
            className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-cyan-400"
          />
          <button
            type="submit"
            disabled={busy || !objective.trim()}
            className="flynn-btn-primary inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold text-white disabled:opacity-45"
          >
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
            Plan
          </button>
        </form>

        {!active ? (
          <div className="flex flex-wrap gap-1.5">
            {PRESETS.map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setObjective(p)}
                className="rounded-lg border border-cyan-500/20 bg-slate-900/70 px-2 py-1 text-left text-[10px] text-cyan-200/85 hover:border-cyan-400/45"
              >
                {p}
              </button>
            ))}
          </div>
        ) : (
          <div className="space-y-2 rounded-xl border border-cyan-500/25 bg-slate-900/70 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="min-w-0 flex-1">
                <span className="font-mono-tech text-[10px] text-slate-500">DEV #{active.id}</span>
                <span className="ml-2 rounded-full border border-cyan-400/35 bg-cyan-500/15 px-2 py-0.5 text-[10px] font-semibold text-cyan-200">
                  {active.status}
                </span>
                <p className="mt-1 text-xs font-medium text-slate-100">{active.objective}</p>
              </div>
              {active.status === 'WAITING_APPROVAL' ? (
                <div className="flex flex-wrap items-center gap-2">
                  <label className="inline-flex items-center gap-1 text-[10px] text-slate-300">
                    <input
                      type="checkbox"
                      checked={approveCmds}
                      onChange={(e) => setApproveCmds(e.target.checked)}
                      className="accent-cyan-400"
                    />
                    Run commands
                  </label>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onApproveTask(active.id, approveCmds)}
                    className="flynn-btn-primary inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-semibold text-white"
                  >
                    <Play className="h-3 w-3" />
                    Approve & Build
                  </button>
                  <button
                    type="button"
                    onClick={() => onCancelTask(active.id)}
                    className="rounded-lg border border-slate-600 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
                  >
                    Cancel
                  </button>
                </div>
              ) : null}
            </div>

            {active.steps.length > 0 ? (
              <ul className="space-y-1 text-[11px]">
                {active.steps.map((s) => (
                  <li key={s.index} className="flex items-center gap-2 text-slate-300">
                    {s.status === 'COMPLETED' ? (
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                    ) : s.status === 'FAILED' ? (
                      <XCircle className="h-3.5 w-3.5 shrink-0 text-rose-400" />
                    ) : (
                      <span className="h-2.5 w-2.5 shrink-0 rounded-full border border-cyan-400/50" />
                    )}
                    <span className="font-medium text-slate-200">{s.title}</span>
                    <span className="truncate text-[10px] text-slate-500">— {s.detail}</span>
                  </li>
                ))}
              </ul>
            ) : null}

            {active.report?.project_path ? (
              <div className="rounded-lg border border-emerald-500/25 bg-emerald-500/10 p-2.5 text-[11px] text-emerald-100">
                <div className="font-semibold">
                  Report · {active.report.files_created?.length ?? 0} created,{' '}
                  {active.report.files_modified?.length ?? 0} modified
                </div>
                <div className="mt-1 font-mono-tech text-[10px] text-emerald-200/90">
                  {active.report.project_path}
                </div>
                {active.report.run_instructions && active.report.run_instructions.length > 0 ? (
                  <pre className="mt-1.5 rounded bg-black/40 p-2 font-mono-tech text-[10px] text-cyan-200">
                    {active.report.run_instructions.join('\n')}
                  </pre>
                ) : null}
                {active.report.remaining_issues && active.report.remaining_issues.length > 0 ? (
                  <ul className="mt-1.5 list-disc pl-4 text-[10px] text-amber-200">
                    {active.report.remaining_issues.map((issue, idx) => (
                      <li key={idx}>{issue}</li>
                    ))}
                  </ul>
                ) : null}
              </div>
            ) : null}
          </div>
        )}
      </div>

      {/* Code Review Results */}
      {reviewResult ? (
        <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/75 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-semibold text-cyan-200">Code Review: {reviewResult.summary}</span>
            <div className="flex gap-1 font-mono-tech text-[10px]">
              {(['CRITICAL', 'HIGH', 'MEDIUM', 'LOW', 'INFORMATIONAL'] as const).map((sev) => (
                <span key={sev} className={`rounded border px-1.5 py-0.5 ${SEV_STYLE[sev]}`}>
                  {sev[0]}:{reviewResult.counts[sev] ?? 0}
                </span>
              ))}
            </div>
          </div>
          {reviewResult.findings.length === 0 ? (
            <p className="text-[11px] text-emerald-300">No issues flagged across inspected files.</p>
          ) : (
            <div className="max-h-40 space-y-1.5 overflow-y-auto">
              {reviewResult.findings.map((f, i) => (
                <div key={i} className={`rounded-lg border px-2.5 py-1.5 text-[11px] ${SEV_STYLE[f.severity]}`}>
                  <div className="flex items-center justify-between font-mono-tech text-[10px]">
                    <span>
                      [{f.severity}] {f.file}:{f.line}
                    </span>
                    <span>conf={Math.round(f.confidence * 100)}%</span>
                  </div>
                  <p className="mt-0.5 font-medium">{f.problem}</p>
                  <p className="text-[10px] opacity-85">Fix: {f.suggestion}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      ) : null}

      {/* Intelligent Debugger */}
      {selectedProjectId ? (
        <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/75 p-3">
          <div className="flex items-center gap-2">
            <Bug className="h-4 w-4 text-cyan-400" />
            <span className="text-xs font-semibold uppercase tracking-[0.15em] text-cyan-200">
              Intelligent Debugger
            </span>
          </div>
          <form onSubmit={handleDebug} className="flex gap-2">
            <input
              value={errorInput}
              onChange={(e) => setErrorInput(e.target.value)}
              placeholder="Paste stack trace or describe 500 error (reads logs & source frames)..."
              className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-[11px] text-slate-100 outline-none focus:border-cyan-400"
            />
            <button
              type="submit"
              disabled={busy || !errorInput.trim()}
              className="rounded-lg border border-cyan-500/35 bg-cyan-500/15 px-3 py-1 text-[11px] text-cyan-100 disabled:opacity-45"
            >
              Diagnose
            </button>
          </form>
          {debugSessions.length > 0 ? (
            <div className="max-h-36 space-y-1.5 overflow-y-auto">
              {debugSessions.slice(0, 4).map((d) => (
                <div key={d.id} className="rounded-lg border border-slate-800 bg-slate-900/60 p-2 text-[11px]">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono-tech text-[10px] text-amber-300">
                      {d.exception_type} · {d.status}
                    </span>
                    {d.status === 'waiting_approval' && d.proposed_fix?.rel_path ? (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => onApplyDebugFix(d.id)}
                        className="rounded bg-cyan-500/25 px-2 py-0.5 text-[10px] font-semibold text-cyan-100"
                      >
                        Approve Fix
                      </button>
                    ) : null}
                  </div>
                  <p className="mt-0.5 text-slate-300">{d.root_cause}</p>
                </div>
              ))}
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}
