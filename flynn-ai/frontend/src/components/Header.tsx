import {
  Activity,
  Bell,
  Bot,
  Cloud,
  Cpu,
  History,
  OctagonAlert,
  Settings,
  Sparkles,
  Volume2,
  VolumeX,
} from 'lucide-react'
import type { ProviderMode, SystemStatusResponse } from '../types/flynn'

interface HeaderProps {
  system: SystemStatusResponse | null
  online: boolean
  providerMode: ProviderMode
  ttsEnabled: boolean
  speaking: boolean
  conversationCount: number
  notifUnread?: number
  onChangeMode: (mode: ProviderMode) => void
  onToggleTts: () => void
  onStopSpeaking: () => void
  onEmergencyStop: () => void
  onOpenNotifications?: () => void
  onOpenHistory: () => void
  onOpenSettings: () => void
}

function formatUptime(seconds: number): string {
  const s = Math.floor(seconds)
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const rem = s % 60
  if (h > 0) return `${h}h ${m}m`
  if (m > 0) return `${m}m ${rem}s`
  return `${rem}s`
}

const MODES: { value: ProviderMode; label: string; icon: typeof Sparkles }[] = [
  { value: 'hybrid', label: 'Hybrid', icon: Sparkles },
  { value: 'cloud', label: 'Cloud', icon: Cloud },
  { value: 'local', label: 'Local', icon: Cpu },
]

export function Header({
  system,
  online,
  providerMode,
  ttsEnabled,
  speaking,
  conversationCount,
  notifUnread = 0,
  onChangeMode,
  onToggleTts,
  onStopSpeaking,
  onEmergencyStop,
  onOpenNotifications,
  onOpenHistory,
  onOpenSettings,
}: HeaderProps) {
  const ai = system?.ai
  const executorBusy =
    (system?.app.executor.busy ?? false) || (system?.app.agent_executor?.busy ?? false)
  const activeProviderLabel = ai?.active_label
    ? `${ai.active_label}${ai.active_model ? ` · ${ai.active_model}` : ''}`
    : 'No provider available'
  const hotkey = system?.app.emergency_hotkey || 'Ctrl+Alt+Esc'

  return (
    <header className="flynn-panel sticky top-0 z-30 rounded-2xl px-4 py-3 sm:px-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        {/* Brand + Online indicator */}
        <div className="flex items-center gap-3.5">
          <div className="relative flex h-11 w-11 items-center justify-center rounded-xl border border-cyan-400/40 bg-slate-950/90 shadow-[0_0_20px_-4px_rgba(34,211,238,0.55)]">
            <svg viewBox="0 0 48 48" className="h-7 w-7" aria-hidden="true">
              <polygon
                points="24,4 42,14 42,34 24,44 6,34 6,14"
                fill="none"
                stroke="#22d3ee"
                strokeWidth="2.5"
              />
              <circle cx="24" cy="24" r="9" fill="none" stroke="#38bdf8" strokeWidth="2.2" />
              <circle cx="24" cy="24" r="3.5" fill="#22d3ee" />
            </svg>
            <span
              className={`absolute -right-1 -top-1 h-3 w-3 rounded-full border-2 border-[#050b18] ${
                online ? 'bg-emerald-400 shadow-[0_0_8px_#34d399]' : 'bg-rose-500 shadow-[0_0_8px_#f43f5e]'
              }`}
            />
          </div>

          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-lg font-bold tracking-[0.22em] text-cyan-50 sm:text-xl">
                FLYNN
              </h1>
              <span className="rounded-full border border-cyan-400/30 bg-cyan-500/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-widest text-cyan-300">
                Stage 6 · Ultimate
              </span>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                  online
                    ? 'border-emerald-400/30 bg-emerald-500/10 text-emerald-300'
                    : 'border-rose-400/30 bg-rose-500/10 text-rose-300'
                }`}
              >
                <Activity className="h-3 w-3" />
                {online ? 'Online' : 'Offline'}
                {online && system ? (
                  <span className="text-emerald-300/70 font-mono-tech">
                    · {formatUptime(system.app.uptime_s)}
                  </span>
                ) : null}
              </span>
            </div>
            <p className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-slate-400">
              <span className="inline-flex items-center gap-1.5">
                <Bot className="h-3.5 w-3.5 text-cyan-400" />
                Active Brain:
                <span className={ai?.active ? 'font-medium text-cyan-200' : 'font-medium text-amber-300'}>
                  {activeProviderLabel}
                </span>
              </span>
              {ai?.last_used?.fallback_used ? (
                <span className="rounded border border-amber-400/30 bg-amber-500/10 px-1.5 py-0.2 text-[10px] text-amber-300">
                  Fallback active
                </span>
              ) : null}
            </p>
          </div>
        </div>

        {/* Controls */}
        <div className="flex flex-wrap items-center gap-2">
          {/* Quick AI Mode Switcher */}
          <div
            className="flex items-center rounded-xl border border-cyan-500/20 bg-slate-950/75 p-1"
            role="group"
            aria-label="AI Provider Mode"
          >
            {MODES.map(({ value, label, icon: Icon }) => {
              const active = providerMode === value
              return (
                <button
                  key={value}
                  type="button"
                  onClick={() => onChangeMode(value)}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${
                    active
                      ? 'bg-cyan-500/20 text-cyan-200 shadow-[0_0_12px_-3px_rgba(34,211,238,0.5)] border border-cyan-400/40'
                      : 'text-slate-400 hover:text-slate-200 border border-transparent'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {label}
                </button>
              )
            })}
          </div>

          {/* Voice Output toggle / Stop speaking */}
          {speaking ? (
            <button
              type="button"
              onClick={onStopSpeaking}
              className="inline-flex items-center gap-1.5 rounded-xl border border-amber-400/40 bg-amber-500/15 px-3 py-2 text-xs font-semibold text-amber-200 transition hover:bg-amber-500/25"
              title="Interrupt FLYNN's spoken response"
            >
              <VolumeX className="h-4 w-4 animate-pulse" />
              Stop Voice
            </button>
          ) : (
            <button
              type="button"
              onClick={onToggleTts}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-medium transition ${
                ttsEnabled
                  ? 'border-cyan-500/25 bg-slate-900/80 text-cyan-200 hover:border-cyan-400/50'
                  : 'border-slate-700/60 bg-slate-900/60 text-slate-400 hover:text-slate-200'
              }`}
              title={ttsEnabled ? 'Voice output is enabled (click to mute)' : 'Voice output is muted'}
            >
              {ttsEnabled ? <Volume2 className="h-4 w-4 text-cyan-400" /> : <VolumeX className="h-4 w-4" />}
              <span className="hidden sm:inline">{ttsEnabled ? 'Voice On' : 'Muted'}</span>
            </button>
          )}

          {/* Emergency Stop */}
          <button
            type="button"
            onClick={onEmergencyStop}
            title={`Emergency Stop (${hotkey}) — halts any running desktop action immediately`}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-semibold transition ${
              executorBusy
                ? 'border-rose-400 bg-rose-600/90 text-white shadow-[0_0_20px_rgba(244,63,94,0.65)] animate-pulse'
                : 'border-rose-500/35 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20 hover:border-rose-400/60'
            }`}
          >
            <OctagonAlert className="h-4 w-4" />
            <span>Emergency Stop</span>
            <span className="hidden xl:inline rounded bg-black/30 px-1.5 py-0.5 text-[10px] font-mono-tech text-rose-200/80">
              {hotkey}
            </span>
          </button>

          {/* Proactive Notifications Bell */}
          {onOpenNotifications ? (
            <button
              type="button"
              onClick={onOpenNotifications}
              className="relative inline-flex items-center gap-1 rounded-xl border border-cyan-500/25 bg-slate-900/80 px-2.5 py-2 text-xs font-medium text-slate-200 transition hover:border-cyan-400/50"
              title="Proactive Notifications"
            >
              <Bell className="h-4 w-4 text-cyan-400" />
              {notifUnread > 0 ? (
                <span className="rounded-full bg-rose-500 px-1.5 py-0.2 font-mono-tech text-[10px] font-bold text-white">
                  {notifUnread}
                </span>
              ) : null}
            </button>
          ) : null}

          {/* Conversations History Drawer */}
          <button
            type="button"
            onClick={onOpenHistory}
            className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-500/25 bg-slate-900/80 px-3 py-2 text-xs font-medium text-slate-200 transition hover:border-cyan-400/50 hover:text-cyan-100"
            title="Conversation History"
          >
            <History className="h-4 w-4 text-cyan-400" />
            <span className="hidden md:inline">Memory</span>
            {conversationCount > 0 ? (
              <span className="rounded-full bg-cyan-500/20 px-1.5 py-0.2 text-[10px] font-mono-tech text-cyan-300">
                {conversationCount}
              </span>
            ) : null}
          </button>

          {/* Settings */}
          <button
            type="button"
            onClick={onOpenSettings}
            className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-500/25 bg-slate-900/80 px-3 py-2 text-xs font-medium text-slate-200 transition hover:border-cyan-400/50 hover:text-cyan-100"
            title="FLYNN Settings & Preferences"
          >
            <Settings className="h-4 w-4 text-cyan-400" />
            <span className="hidden sm:inline">Settings</span>
          </button>
        </div>
      </div>
    </header>
  )
}
