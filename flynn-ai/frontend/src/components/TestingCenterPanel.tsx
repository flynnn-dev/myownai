import { CheckCircle2, FlaskConical, Loader2, Play, ShieldCheck, XCircle } from 'lucide-react'
import type { TestRunItem } from '../types/flynn'

interface TestingCenterPanelProps {
  detectedFrameworks: string[]
  results: TestRunItem[]
  busy: boolean
  onRunTests: (scope: 'unit' | 'build' | 'all') => void
}

export function TestingCenterPanel({
  detectedFrameworks,
  results,
  busy,
  onRunTests,
}: TestingCenterPanelProps) {
  const latest = results[0] ?? null

  return (
    <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/75 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <FlaskConical className="h-4 w-4 text-cyan-400" />
          <span className="text-xs font-semibold uppercase tracking-[0.15em] text-cyan-200">
            Testing & Build Center
          </span>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <button
            type="button"
            disabled={busy}
            onClick={() => onRunTests('unit')}
            className="inline-flex items-center gap-1 rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 text-[11px] text-cyan-200 hover:bg-cyan-500/20 disabled:opacity-50"
          >
            <Play className="h-3 w-3" />
            Unit Tests
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onRunTests('build')}
            className="inline-flex items-center gap-1 rounded-lg border border-blue-500/30 bg-blue-500/10 px-2.5 py-1 text-[11px] text-blue-200 hover:bg-blue-500/20 disabled:opacity-50"
          >
            <ShieldCheck className="h-3 w-3" />
            Validate Build
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onRunTests('all')}
            className="flynn-btn-primary inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-semibold text-white disabled:opacity-50"
          >
            {busy ? <Loader2 className="h-3 w-3 animate-spin" /> : <Play className="h-3 w-3" />}
            Run All
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
        <span className="text-slate-500">Detected runners:</span>
        {detectedFrameworks.length > 0 ? (
          detectedFrameworks.map((fw) => (
            <span
              key={fw}
              className="rounded-md border border-cyan-500/25 bg-slate-900 px-2 py-0.5 font-mono-tech text-cyan-300"
            >
              {fw}
            </span>
          ))
        ) : (
          <span className="text-slate-500">None detected yet (syntax/build validators still available)</span>
        )}
      </div>

      {results.length === 0 ? (
        <p className="py-5 text-center text-xs text-slate-500">
          No test or build validation runs recorded for this project yet.
        </p>
      ) : (
        <div className="space-y-2">
          {results.slice(0, 8).map((r) => (
            <div key={r.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-2">
                  {r.status === 'passed' ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                  ) : r.status === 'failed' ? (
                    <XCircle className="h-3.5 w-3.5 text-rose-400" />
                  ) : (
                    <FlaskConical className="h-3.5 w-3.5 text-slate-400" />
                  )}
                  <span className="font-semibold text-slate-100">{r.framework}</span>
                  <span className="font-mono-tech text-[10px] text-slate-400">{r.command}</span>
                </div>
                <div className="flex items-center gap-2 font-mono-tech text-[10px]">
                  <span className="text-emerald-300">P:{r.passed_count}</span>
                  <span className="text-rose-300">F:{r.failed_count}</span>
                  <span className="text-slate-400">S:{r.skipped_count}</span>
                  <span className="text-slate-500">{r.duration_ms}ms</span>
                </div>
              </div>
              <p className="mt-1 text-[11px] text-slate-300">{r.summary}</p>
            </div>
          ))}
          {latest?.output ? (
            <pre className="max-h-40 overflow-auto rounded-lg bg-black/50 p-2.5 font-mono-tech text-[10px] text-slate-300">
              {latest.output}
            </pre>
          ) : null}
        </div>
      )}
    </div>
  )
}
