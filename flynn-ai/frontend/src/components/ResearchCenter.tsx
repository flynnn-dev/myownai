import { useState, type FormEvent } from 'react'
import {
  AlertTriangle,
  BookOpen,
  Download,
  ExternalLink,
  FileCode2,
  FileText,
  History,
  Loader2,
  OctagonAlert,
  Search,
  Sparkles,
} from 'lucide-react'
import type { ResearchReportMeta, ResearchTask } from '../types/flynn'

interface ResearchCenterProps {
  tasks: ResearchTask[]
  selectedTaskId: number | null
  reports: ResearchReportMeta[]
  starting: boolean
  exporting: boolean
  onSelectTask: (id: number) => void
  onStartResearch: (objective: string) => void
  onCancelResearch: (id: number) => void
  onExportReport: (taskId: number, fmt: 'markdown' | 'html' | 'pdf') => void
}

const PRESETS = [
  'Research the latest Laravel documentation, find the installation instructions, compare the available methods, and prepare a report with source links.',
  'Research FastAPI background tasks and WebSockets documentation with citations.',
]

const STATUS_STYLE: Record<string, string> = {
  PLANNING: 'border-blue-400/40 bg-blue-500/15 text-blue-200 animate-pulse',
  SEARCHING: 'border-cyan-400/50 bg-cyan-500/20 text-cyan-100 animate-pulse',
  COLLECTING: 'border-sky-400/50 bg-sky-500/20 text-sky-100 animate-pulse',
  ANALYZING: 'border-indigo-400/50 bg-indigo-500/20 text-indigo-100 animate-pulse',
  COMPLETED: 'border-emerald-400/40 bg-emerald-500/15 text-emerald-200',
  FAILED: 'border-rose-500/40 bg-rose-500/15 text-rose-200',
  CANCELLED: 'border-slate-600 bg-slate-800 text-slate-400',
}

export function ResearchCenter({
  tasks,
  selectedTaskId,
  reports,
  starting,
  exporting,
  onSelectTask,
  onStartResearch,
  onCancelResearch,
  onExportReport,
}: ResearchCenterProps) {
  const [objective, setObjective] = useState('')
  const [subTab, setSubTab] = useState<'summary' | 'sources' | 'report' | 'history'>('summary')

  const active =
    tasks.find((t) => t.id === selectedTaskId) ??
    tasks.find((t) => ['PLANNING', 'SEARCHING', 'COLLECTING', 'ANALYZING'].includes(t.status)) ??
    tasks[0] ??
    null

  const isRunning = Boolean(
    active && ['PENDING', 'PLANNING', 'SEARCHING', 'COLLECTING', 'ANALYZING'].includes(active.status),
  )

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    const clean = objective.trim()
    if (!clean || starting) return
    setObjective('')
    onStartResearch(clean)
  }

  return (
    <section className="flynn-panel flex flex-col gap-3 rounded-2xl p-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <BookOpen className="h-4 w-4 text-cyan-400" />
          <h2 className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-200">
            Web Research Center
          </h2>
        </div>
        {active?.search_provider ? (
          <span className="rounded-md border border-cyan-500/20 bg-slate-900 px-2 py-0.5 font-mono-tech text-[10px] text-cyan-300">
            Provider: {active.search_provider}
          </span>
        ) : null}
      </div>

      <form onSubmit={handleSubmit} className="flex gap-2">
        <input
          value={objective}
          onChange={(e) => setObjective(e.target.value)}
          placeholder="Ask FLYNN to research docs, compare options, and produce a cited report..."
          className="flex-1 rounded-xl border border-cyan-500/25 bg-slate-950/90 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-cyan-400"
        />
        <button
          type="submit"
          disabled={starting || !objective.trim()}
          className="flynn-btn-primary inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold text-white disabled:opacity-45"
        >
          {starting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Search className="h-3.5 w-3.5" />}
          Research
        </button>
      </form>

      {!active ? (
        <div className="space-y-2 rounded-xl border border-dashed border-cyan-500/20 bg-slate-950/45 p-4 text-center">
          <p className="text-xs text-slate-400">Start a live multi-source research task:</p>
          <div className="flex flex-wrap justify-center gap-1.5">
            {PRESETS.map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setObjective(p)}
                className="rounded-lg border border-cyan-500/20 bg-slate-900/80 px-2.5 py-1 text-left text-[11px] text-cyan-200/90 hover:border-cyan-400/50"
              >
                {p}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <>
          {/* Active Research Header */}
          <div className="rounded-xl border border-cyan-500/25 bg-slate-950/80 p-3">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-mono-tech text-[10px] text-slate-500">RESEARCH #{active.id}</span>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                      STATUS_STYLE[active.status] ?? 'border-slate-700 bg-slate-900 text-slate-300'
                    }`}
                  >
                    {active.status}
                  </span>
                  <span className="font-mono-tech text-[10px] text-cyan-300">
                    {active.sources.length} source(s)
                  </span>
                </div>
                <p className="mt-1 text-xs font-medium text-slate-100">{active.objective}</p>
              </div>

              {isRunning ? (
                <button
                  type="button"
                  onClick={() => onCancelResearch(active.id)}
                  className="inline-flex items-center gap-1 rounded-lg bg-rose-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-rose-500"
                >
                  <OctagonAlert className="h-3.5 w-3.5" />
                  Stop
                </button>
              ) : null}
            </div>

            {active.queries.length > 0 ? (
              <div className="mt-2 flex flex-wrap gap-1">
                {active.queries.map((q, i) => (
                  <span
                    key={i}
                    className="rounded border border-cyan-500/20 bg-slate-900 px-1.5 py-0.5 font-mono-tech text-[10px] text-slate-300"
                  >
                    q: {q}
                  </span>
                ))}
              </div>
            ) : null}

            {active.error ? (
              <div className="mt-2 flex items-start gap-1.5 rounded-lg border border-rose-500/35 bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-200">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{active.error}</span>
              </div>
            ) : null}
          </div>

          {/* Sub-tabs */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-cyan-500/15 text-[11px]">
            <div className="flex items-center gap-1">
              {[
                { id: 'summary' as const, label: 'Findings', icon: Sparkles },
                { id: 'sources' as const, label: `Sources (${active.sources.length})`, icon: ExternalLink },
                { id: 'report' as const, label: 'Cited Report', icon: FileText },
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

            {active.status === 'COMPLETED' ? (
              <div className="flex items-center gap-1 pb-1">
                <button
                  type="button"
                  disabled={exporting}
                  onClick={() => onExportReport(active.id, 'markdown')}
                  className="inline-flex items-center gap-1 rounded border border-cyan-500/25 bg-slate-900 px-2 py-0.5 text-[10px] text-cyan-200 hover:border-cyan-400/50"
                >
                  <Download className="h-2.5 w-2.5" />
                  MD
                </button>
                <button
                  type="button"
                  disabled={exporting}
                  onClick={() => onExportReport(active.id, 'html')}
                  className="inline-flex items-center gap-1 rounded border border-cyan-500/25 bg-slate-900 px-2 py-0.5 text-[10px] text-cyan-200 hover:border-cyan-400/50"
                >
                  <FileCode2 className="h-2.5 w-2.5" />
                  HTML
                </button>
                <button
                  type="button"
                  disabled={exporting}
                  onClick={() => onExportReport(active.id, 'pdf')}
                  className="inline-flex items-center gap-1 rounded border border-cyan-500/25 bg-slate-900 px-2 py-0.5 text-[10px] text-cyan-200 hover:border-cyan-400/50"
                >
                  <FileText className="h-2.5 w-2.5" />
                  PDF
                </button>
              </div>
            ) : null}
          </div>

          {subTab === 'summary' ? (
            <div className="max-h-72 space-y-2.5 overflow-y-auto pr-1 text-xs">
              <p className="leading-relaxed text-slate-200">
                {active.analysis?.executive_summary || active.summary || 'Collecting and analyzing sources...'}
              </p>

              {(active.analysis?.claims ?? []).length > 0 ? (
                <ul className="space-y-1.5">
                  {active.analysis.claims!.map((c, idx) => (
                    <li
                      key={idx}
                      className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-2 text-[11px] text-slate-200"
                    >
                      <span>{c.claim}</span>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5">
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[9px] uppercase text-slate-400">
                          {c.category}
                        </span>
                        {c.source_urls.map((u, ui) => (
                          <a
                            key={u}
                            href={u}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-0.5 rounded bg-cyan-500/10 px-1.5 py-0.5 text-[10px] text-cyan-300 hover:underline"
                          >
                            <ExternalLink className="h-2.5 w-2.5" />[{c.source_indices[ui] ?? ui + 1}]
                          </a>
                        ))}
                      </div>
                    </li>
                  ))}
                </ul>
              ) : null}

              {(active.analysis?.limitations ?? []).length > 0 ? (
                <div className="rounded-lg border border-amber-500/25 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-200/90">
                  <strong>Limitations & Notes:</strong> {active.analysis.limitations!.join(' · ')}
                </div>
              ) : null}
            </div>
          ) : null}

          {subTab === 'sources' ? (
            <div className="max-h-72 space-y-2 overflow-y-auto pr-1 text-[11px]">
              {active.sources.map((src, i) => (
                <div
                  key={src.id}
                  className="rounded-xl border border-slate-800 bg-slate-950/75 p-2.5"
                >
                  <div className="flex items-start justify-between gap-2">
                    <a
                      href={src.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 font-semibold text-cyan-200 hover:underline"
                    >
                      <span>[{i + 1}]</span>
                      <span>{src.title || src.url}</span>
                      <ExternalLink className="h-3 w-3 shrink-0" />
                    </a>
                    <span className="shrink-0 rounded border border-cyan-500/25 bg-cyan-500/10 px-1.5 py-0.5 text-[9px] text-cyan-300">
                      {src.source_type}
                    </span>
                  </div>
                  <p className="mt-1 text-[10px] text-slate-400">{src.reliability_note}</p>
                  <p className="mt-1 text-[10px] font-mono-tech text-slate-500">
                    Author: {src.author || 'Not provided'} · Published: {src.published_at || 'Not provided'} ·
                    Accessed: {new Date(src.accessed_at).toLocaleString()}
                  </p>
                </div>
              ))}
            </div>
          ) : null}

          {subTab === 'report' ? (
            <div className="space-y-2">
              <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950/90 p-3 font-mono-tech text-[11px] text-slate-200">
                {active.report_markdown || 'Report will appear once analysis completes.'}
              </pre>
              {active.reports.length > 0 ? (
                <div className="space-y-1 text-[10px]">
                  <p className="font-medium text-slate-400">Exported Reports</p>
                  {active.reports.map((rep) => (
                    <div
                      key={rep.id}
                      className="flex items-center justify-between rounded border border-slate-800 bg-slate-950/70 px-2.5 py-1.5"
                    >
                      <span className="truncate font-mono-tech text-slate-300">
                        {rep.format.toUpperCase()} · {rep.file_path}
                      </span>
                      <span className="text-emerald-300">Saved</span>
                    </div>
                  ))}
                </div>
              ) : null}
            </div>
          ) : null}

          {subTab === 'history' ? (
            <div className="max-h-72 space-y-1.5 overflow-y-auto pr-1 text-[11px]">
              {tasks.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => {
                    onSelectTask(t.id)
                    setSubTab('summary')
                  }}
                  className={`flex w-full items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-left transition ${
                    t.id === active.id
                      ? 'border-cyan-400/50 bg-cyan-500/15'
                      : 'border-slate-800 bg-slate-950/65 hover:border-cyan-500/30'
                  }`}
                >
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-medium text-slate-100">
                      #{t.id} · {t.objective}
                    </div>
                    <div className="font-mono-tech text-[10px] text-slate-400">
                      {t.sources.length} source(s) · {new Date(t.created_at).toLocaleString()}
                    </div>
                  </div>
                  <span
                    className={`shrink-0 rounded-full border px-2 py-0.5 text-[9px] font-semibold ${
                      STATUS_STYLE[t.status] ?? 'border-slate-700 bg-slate-900 text-slate-300'
                    }`}
                  >
                    {t.status}
                  </span>
                </button>
              ))}
              {reports.length > 0 ? (
                <div className="pt-2 text-[10px] text-slate-400">
                  Total saved report exports: {reports.length}
                </div>
              ) : null}
            </div>
          ) : null}
        </>
      )}
    </section>
  )
}
