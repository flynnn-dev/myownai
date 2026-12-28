import { useState, type FormEvent } from 'react'
import { ExternalLink, Loader2, Scale } from 'lucide-react'
import type { ComparisonResult } from '../types/flynn'

interface ComparisonWorkspaceProps {
  comparison: ComparisonResult | null
  busy: boolean
  onRunComparison: (payload: { objective: string; subjects?: string[]; criteria?: string[] }) => void
}

export function ComparisonWorkspace({
  comparison,
  busy,
  onRunComparison,
}: ComparisonWorkspaceProps) {
  const [objective, setObjective] = useState('')
  const [subjectsText, setSubjectsText] = useState('')
  const [criteriaText, setCriteriaText] = useState('')

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (!objective.trim() || busy) return
    const subjects = subjectsText
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
    const criteria = criteriaText
      .split(',')
      .map((c) => c.trim())
      .filter(Boolean)
    onRunComparison({
      objective: objective.trim(),
      subjects: subjects.length ? subjects : undefined,
      criteria: criteria.length ? criteria : undefined,
    })
  }

  return (
    <section className="flynn-panel flex flex-col gap-3 rounded-2xl p-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Scale className="h-4 w-4 text-cyan-400" />
          <h2 className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-200">
            Comparison Workspace
          </h2>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="space-y-2">
        <div className="flex gap-2">
          <input
            value={objective}
            onChange={(e) => setObjective(e.target.value)}
            placeholder="Compare options (e.g., Compare Laravel installation methods or 5 AI coding assistants)..."
            className="flex-1 rounded-xl border border-cyan-500/25 bg-slate-950/90 px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-cyan-400"
          />
          <button
            type="submit"
            disabled={busy || !objective.trim()}
            className="flynn-btn-primary inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-45"
          >
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Scale className="h-3.5 w-3.5" />}
            Compare
          </button>
        </div>
        <div className="grid gap-2 sm:grid-cols-2">
          <input
            value={subjectsText}
            onChange={(e) => setSubjectsText(e.target.value)}
            placeholder="Optional subjects (comma-separated)"
            className="rounded-lg border border-slate-800 bg-slate-950/75 px-2.5 py-1 text-[11px] text-slate-200 placeholder-slate-500 outline-none focus:border-cyan-400/50"
          />
          <input
            value={criteriaText}
            onChange={(e) => setCriteriaText(e.target.value)}
            placeholder="Optional criteria (e.g. Pricing, Requirements)"
            className="rounded-lg border border-slate-800 bg-slate-950/75 px-2.5 py-1 text-[11px] text-slate-200 placeholder-slate-500 outline-none focus:border-cyan-400/50"
          />
        </div>
      </form>

      {!comparison || !comparison.rows?.length ? (
        <div className="rounded-xl border border-dashed border-cyan-500/20 bg-slate-950/40 p-4 text-center text-[11px] text-slate-500">
          Run a comparison or a research task mentioning comparisons to populate a cited comparison matrix.
        </div>
      ) : (
        <div className="space-y-2.5">
          <p className="text-xs text-slate-200">{comparison.summary}</p>
          <div className="overflow-x-auto rounded-xl border border-cyan-500/20">
            <table className="w-full border-collapse text-left text-[11px]">
              <thead>
                <tr className="bg-slate-950/90 text-cyan-200">
                  <th className="border-b border-cyan-500/20 px-3 py-2 font-semibold">Criterion</th>
                  {comparison.subjects.map((subj) => (
                    <th key={subj} className="border-b border-cyan-500/20 px-3 py-2 font-semibold">
                      {subj}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {comparison.rows.map((row) => (
                  <tr key={row.criterion} className="border-b border-slate-800/80 last:border-0">
                    <td className="px-3 py-2 font-medium text-slate-200 align-top">{row.criterion}</td>
                    {comparison.subjects.map((subj) => {
                      const cell = row.cells[subj]
                      const unavailable = !cell || cell.status === 'unavailable'
                      return (
                        <td key={subj} className="px-3 py-2 align-top text-slate-300">
                          <span
                            className={
                              unavailable
                                ? 'italic text-amber-300/85'
                                : cell.status === 'negative'
                                  ? 'text-rose-300'
                                  : 'text-slate-200'
                            }
                          >
                            {cell?.value || 'Unavailable'}
                          </span>
                          {cell?.source_urls?.length ? (
                            <div className="mt-1 flex flex-wrap gap-1">
                              {cell.source_urls.slice(0, 2).map((u, idx) => (
                                <a
                                  key={u}
                                  href={u}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="inline-flex items-center gap-0.5 rounded bg-cyan-500/10 px-1.5 py-0.5 text-[9px] text-cyan-300 hover:underline"
                                >
                                  <ExternalLink className="h-2.5 w-2.5" />
                                  src {idx + 1}
                                </a>
                              ))}
                            </div>
                          ) : null}
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {comparison.limitations?.length ? (
            <div className="rounded-lg border border-amber-500/25 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-200/90">
              <strong>Limitations:</strong> {comparison.limitations.join(' · ')}
            </div>
          ) : null}
        </div>
      )}
    </section>
  )
}
