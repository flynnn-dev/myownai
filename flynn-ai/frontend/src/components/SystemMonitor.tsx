import {
  AppWindow,
  CheckCircle2,
  Cloud,
  Cpu,
  Globe,
  HardDrive,
  MemoryStick,
  RefreshCw,
  Server,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import type { SystemStatusResponse } from '../types/flynn'

interface SystemMonitorProps {
  system: SystemStatusResponse | null
  refreshing: boolean
  onRefreshProviders: () => void
}

function Sparkline({ data, stroke }: { data: number[]; stroke: string }) {
  const points = data.length > 1 ? data : [0, ...(data.length ? data : [0])]
  const width = 160
  const height = 34
  const coords = points.map((val, idx) => {
    const x = (idx / Math.max(1, points.length - 1)) * width
    const clamped = Math.max(0, Math.min(100, val))
    const y = height - (clamped / 100) * (height - 4) - 2
    return `${x.toFixed(1)},${y.toFixed(1)}`
  })
  const area = `0,${height} ${coords.join(' ')} ${width},${height}`
  const gradId = `grad-${stroke.replace('#', '')}`

  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="h-8 w-full overflow-visible" preserveAspectRatio="none">
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={stroke} stopOpacity="0.32" />
          <stop offset="100%" stopColor={stroke} stopOpacity="0.02" />
        </linearGradient>
      </defs>
      <polygon points={area} fill={`url(#${gradId})`} />
      <polyline fill="none" stroke={stroke} strokeWidth="1.8" strokeLinejoin="round" points={coords.join(' ')} />
    </svg>
  )
}

export function SystemMonitor({ system, refreshing, onRefreshProviders }: SystemMonitorProps) {
  const res = system?.resources
  const cpuPct = res?.cpu.percent ?? 0
  const ramPct = res?.ram.percent ?? 0
  const cloud = system?.ai.providers.cloud
  const local = system?.ai.providers.local

  return (
    <section className="flynn-panel flex flex-col gap-3.5 rounded-2xl p-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Server className="h-4 w-4 text-cyan-400" />
          <h2 className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-200">
            System Monitor
          </h2>
        </div>
        <button
          type="button"
          onClick={onRefreshProviders}
          disabled={refreshing}
          className="inline-flex items-center gap-1 rounded-lg border border-cyan-500/20 bg-slate-900/70 px-2 py-1 text-[11px] text-slate-300 transition hover:border-cyan-400/50 hover:text-cyan-100 disabled:opacity-50"
          title="Re-check AI provider connections"
        >
          <RefreshCw className={`h-3 w-3 ${refreshing ? 'animate-spin text-cyan-400' : ''}`} />
          Verify AI
        </button>
      </div>

      {/* CPU & RAM Cards */}
      <div className="grid grid-cols-2 gap-2.5">
        <div className="rounded-xl border border-cyan-500/15 bg-slate-950/65 p-3">
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-slate-400">
              <Cpu className="h-3.5 w-3.5 text-cyan-400" />
              CPU
            </span>
            <span className="font-mono-tech text-sm font-bold text-cyan-200">
              {cpuPct.toFixed(1)}%
            </span>
          </div>
          <div className="mt-2">
            <Sparkline data={res?.history.cpu ?? []} stroke="#22d3ee" />
          </div>
          <p className="mt-1 text-[10px] text-slate-500 font-mono-tech">
            {res?.cpu.cores ?? '—'} logical cores
          </p>
        </div>

        <div className="rounded-xl border border-blue-500/15 bg-slate-950/65 p-3">
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-slate-400">
              <MemoryStick className="h-3.5 w-3.5 text-blue-400" />
              RAM
            </span>
            <span className="font-mono-tech text-sm font-bold text-blue-200">
              {ramPct.toFixed(1)}%
            </span>
          </div>
          <div className="mt-2">
            <Sparkline data={res?.history.ram ?? []} stroke="#3b82f6" />
          </div>
          <p className="mt-1 text-[10px] text-slate-500 font-mono-tech">
            {res ? `${res.ram.used_gb} / ${res.ram.total_gb} GB` : '—'}
          </p>
        </div>
      </div>

      {/* Disk + Process telemetry strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800/80 bg-slate-950/50 px-3 py-2 text-[11px] text-slate-400">
        <span className="inline-flex items-center gap-1.5 font-mono-tech">
          <HardDrive className="h-3.5 w-3.5 text-cyan-400/80" />
          Disk:{' '}
          <strong className="font-medium text-slate-200">
            {res?.disk ? `${res.disk.used_gb}/${res.disk.total_gb} GB (${res.disk.percent}%)` : '—'}
          </strong>
        </span>
        <span className="font-mono-tech">
          FLYNN RSS:{' '}
          <strong className="font-medium text-slate-200">
            {res?.process ? `${res.process.memory_mb} MB` : '—'}
          </strong>
        </span>
      </div>

      {res?.gpu ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-cyan-500/15 bg-slate-950/60 px-3 py-2 text-[11px] text-slate-300">
          <span className="font-semibold text-cyan-200">{res.gpu.name}</span>
          <span className="font-mono-tech text-[10px] text-slate-300">
            {res.gpu.utilization_percent}% · {res.gpu.vram_used_mb}/{res.gpu.vram_total_mb} MiB · {res.gpu.temperature_c}°C
          </span>
        </div>
      ) : null}

      {/* AI Providers */}
      <div className="space-y-2">
        <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
          AI Providers
        </p>
        {[
          { item: cloud, icon: Cloud, fallbackName: 'OpenAI (Cloud)' },
          { item: local, icon: Cpu, fallbackName: 'Ollama (Local)' },
        ].map(({ item, icon: Icon, fallbackName }) => {
          const isActive = Boolean(item && system?.ai.active === item.name)
          return (
            <div
              key={fallbackName}
              className={`rounded-xl border px-3 py-2.5 transition ${
                isActive
                  ? 'border-cyan-400/40 bg-cyan-500/10'
                  : 'border-slate-800/80 bg-slate-950/60'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <Icon className={`h-3.5 w-3.5 shrink-0 ${item?.available ? 'text-cyan-400' : 'text-slate-500'}`} />
                  <span className="truncate text-xs font-semibold text-slate-100">
                    {item?.label ?? fallbackName}
                  </span>
                  {item?.model ? (
                    <span className="truncate rounded bg-slate-900/90 px-1.5 py-0.5 text-[10px] font-mono-tech text-cyan-300/90">
                      {item.model}
                    </span>
                  ) : null}
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  {item?.latency_ms != null ? (
                    <span className="text-[10px] font-mono-tech text-slate-400">{item.latency_ms}ms</span>
                  ) : null}
                  {item?.available ? (
                    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-300">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {isActive ? 'Active' : 'Ready'}
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-300/90">
                      <XCircle className="h-3.5 w-3.5 text-rose-400" />
                      Offline
                    </span>
                  )}
                </div>
              </div>
              {item?.detail ? (
                <p className="mt-1 truncate text-[11px] text-slate-400" title={item.detail}>
                  {item.detail}
                </p>
              ) : null}
            </div>
          )
        })}
      </div>

      {/* Current Application & Browser Indicator */}
      <div className="space-y-1.5 rounded-xl border border-cyan-500/15 bg-slate-950/60 px-3 py-2 text-[11px]">
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-slate-400">
            <AppWindow className="h-3.5 w-3.5 text-cyan-400" />
            Active Window
          </span>
          <span className="max-w-[200px] truncate font-medium text-cyan-100">
            {system?.app.active_window?.title || system?.app.active_window?.process || 'Desktop'}
          </span>
        </div>
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-slate-400">
            <Globe className="h-3.5 w-3.5 text-blue-400" />
            Managed Browser
          </span>
          <span className="max-w-[200px] truncate font-mono-tech text-slate-300">
            {system?.app.browser?.open
              ? system.app.browser.url || 'Open'
              : 'Idle'}
          </span>
        </div>
      </div>

      {/* Allowlisted Applications */}
      <div className="space-y-1.5">
        <p className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-slate-400">
          <ShieldCheck className="h-3.5 w-3.5 text-cyan-400" />
          Allowlisted Apps
        </p>
        <div className="flex flex-wrap gap-1.5">
          {(system?.apps ?? []).map((app) => (
            <span
              key={app.key}
              className={`inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 text-[11px] ${
                app.installed
                  ? 'border-cyan-500/20 bg-slate-900/80 text-slate-200'
                  : 'border-slate-800 bg-slate-950/40 text-slate-500 line-through'
              }`}
              title={app.installed ? `${app.label} ready` : `${app.label} not found`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${app.installed ? 'bg-cyan-400' : 'bg-slate-600'}`}
              />
              {app.label}
            </span>
          ))}
        </div>
      </div>
    </section>
  )
}
