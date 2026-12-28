import { useState } from 'react'
import { Cpu, Play, RefreshCw, Shield, XCircle } from 'lucide-react'
import type { AppProfileItem, InstalledAppItem, RunningProcessItem } from '../types/flynn'

interface AppManagerPanelProps {
  processes: RunningProcessItem[]
  installedApps: InstalledAppItem[]
  profiles: AppProfileItem[]
  busy: boolean
  onRefresh: (sortBy: 'ram' | 'cpu') => void
  onLaunchApp: (app: string) => void
  onCloseApp: (pid: number, name: string, force: boolean) => void
  onLaunchProfile: (name: string) => void
}

export function AppManagerPanel({
  processes,
  installedApps,
  profiles,
  busy,
  onRefresh,
  onLaunchApp,
  onCloseApp,
  onLaunchProfile,
}: AppManagerPanelProps) {
  const [sortBy, setSortBy] = useState<'ram' | 'cpu'>('ram')
  const [confirmClose, setConfirmClose] = useState<RunningProcessItem | null>(null)

  return (
    <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/75 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Cpu className="h-4 w-4 text-cyan-400" />
          <span className="text-xs font-semibold uppercase tracking-[0.15em] text-cyan-200">
            Application Manager
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => {
              const next = sortBy === 'ram' ? 'cpu' : 'ram'
              setSortBy(next)
              onRefresh(next)
            }}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-[10px] text-cyan-200"
          >
            Sort: {sortBy.toUpperCase()}
          </button>
          <button
            type="button"
            onClick={() => onRefresh(sortBy)}
            className="rounded-lg border border-slate-700 bg-slate-900 p-1 text-slate-400 hover:text-cyan-200"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Approved launcher bar */}
      <div className="flex flex-wrap gap-1.5">
        {installedApps.map((a) => (
          <button
            key={a.key}
            type="button"
            disabled={!a.installed || busy}
            onClick={() => onLaunchApp(a.key)}
            className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[10px] ${
              a.installed
                ? 'border-cyan-500/30 bg-cyan-500/10 text-cyan-100 hover:bg-cyan-500/20'
                : 'border-slate-800 bg-slate-900/50 text-slate-600'
            }`}
          >
            <Play className="h-2.5 w-2.5" />
            {a.label}
          </button>
        ))}
      </div>

      {profiles.length > 0 ? (
        <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
          <span className="text-slate-500">Profiles:</span>
          {profiles.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => onLaunchProfile(p.name)}
              className="rounded-lg border border-blue-400/35 bg-blue-500/15 px-2 py-0.5 text-blue-100"
            >
              Launch {p.name}
            </button>
          ))}
        </div>
      ) : null}

      {confirmClose ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rose-500/45 bg-rose-500/15 px-3 py-2 text-[11px] text-rose-100">
          <span>
            Confirm closing <strong>{confirmClose.name}</strong> (PID {confirmClose.pid})?
          </span>
          <div className="flex gap-2">
            <button type="button" onClick={() => setConfirmClose(null)} className="text-slate-300">
              Cancel
            </button>
            <button
              type="button"
              onClick={() => {
                onCloseApp(confirmClose.pid, confirmClose.name, false)
                setConfirmClose(null)
              }}
              className="rounded bg-rose-500/35 px-2 py-0.5 font-semibold"
            >
              Approve Close
            </button>
          </div>
        </div>
      ) : null}

      <div className="max-h-60 space-y-1 overflow-y-auto pr-1">
        {processes.map((p) => (
          <div
            key={p.pid}
            className="flex items-center justify-between gap-2 rounded-lg border border-slate-800/80 bg-slate-900/50 px-2.5 py-1 text-[11px]"
          >
            <div className="flex min-w-0 items-center gap-2">
              {p.critical ? <Shield className="h-3 w-3 shrink-0 text-amber-400" /> : null}
              <span className="truncate font-mono-tech text-slate-200">{p.name}</span>
              <span className="text-[10px] text-slate-500">#{p.pid}</span>
            </div>
            <div className="flex shrink-0 items-center gap-2 font-mono-tech text-[10px]">
              <span className="text-cyan-300">{p.ram_mb.toFixed(1)} MB</span>
              <span className="text-slate-400">{p.cpu_percent.toFixed(1)}%</span>
              {!p.critical ? (
                <button
                  type="button"
                  onClick={() => setConfirmClose(p)}
                  title="Request approval to close process"
                  className="text-slate-500 hover:text-rose-300"
                >
                  <XCircle className="h-3.5 w-3.5" />
                </button>
              ) : null}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
