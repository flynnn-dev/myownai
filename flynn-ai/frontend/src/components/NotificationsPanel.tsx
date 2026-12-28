import { Bell, CheckCheck, RefreshCw, Trash2 } from 'lucide-react'
import type { NotificationItem, NotificationSettingsData } from '../types/flynn'

interface NotificationsPanelProps {
  items: NotificationItem[]
  settings: NotificationSettingsData | null
  onCheckNow: () => void
  onMarkAllRead: () => void
  onDelete: (id: number) => void
  onUpdateSettings: (patch: Partial<NotificationSettingsData>) => void
}

export function NotificationsPanel({
  items,
  settings,
  onCheckNow,
  onMarkAllRead,
  onDelete,
  onUpdateSettings,
}: NotificationsPanelProps) {
  return (
    <div className="space-y-3.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-cyan-50">Proactive Notifications</h3>
          <p className="text-[11px] text-slate-400">
            Monitors only explicitly configured events (failures, schedules, crashes, builds). Never keystrokes or mic.
          </p>
        </div>
        <div className="flex gap-1.5">
          <button
            type="button"
            onClick={onCheckNow}
            className="inline-flex items-center gap-1 rounded-lg border border-cyan-500/25 bg-slate-900 px-2.5 py-1 text-[11px] text-cyan-200"
          >
            <RefreshCw className="h-3 w-3" />
            Check Now
          </button>
          <button
            type="button"
            onClick={onMarkAllRead}
            className="inline-flex items-center gap-1 rounded-lg border border-cyan-500/25 bg-slate-900 px-2.5 py-1 text-[11px] text-cyan-200"
          >
            <CheckCheck className="h-3 w-3" />
            Mark All Read
          </button>
        </div>
      </div>

      {settings ? (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-cyan-500/15 bg-slate-950/65 px-3 py-2 text-[11px]">
          <label className="flex items-center gap-1.5 text-slate-200">
            <input
              type="checkbox"
              checked={settings.enabled}
              onChange={(e) => onUpdateSettings({ enabled: e.target.checked })}
              className="accent-cyan-400"
            />
            Enabled
          </label>
          <label className="flex items-center gap-1.5 text-slate-200">
            <input
              type="checkbox"
              checked={settings.quiet_hours_enabled}
              onChange={(e) => onUpdateSettings({ quiet_hours_enabled: e.target.checked })}
              className="accent-cyan-400"
            />
            Quiet hours ({settings.quiet_start}–{settings.quiet_end})
          </label>
          <select
            value={settings.min_priority}
            onChange={(e) =>
              onUpdateSettings({ min_priority: e.target.value as 'low' | 'normal' | 'high' | 'critical' })
            }
            className="rounded border border-cyan-500/20 bg-slate-900 px-2 py-0.5 text-[11px] text-slate-100"
          >
            <option value="low">Min: Low</option>
            <option value="normal">Min: Normal</option>
            <option value="high">Min: High</option>
            <option value="critical">Min: Critical</option>
          </select>
        </div>
      ) : null}

      <div className="max-h-72 space-y-1.5 overflow-y-auto">
        {items.length === 0 ? (
          <div className="flex items-center gap-2 rounded-xl border border-dashed border-cyan-500/20 bg-slate-950/50 p-4 text-[11px] text-slate-400">
            <Bell className="h-4 w-4 text-cyan-400/70" />
            No notifications right now.
          </div>
        ) : (
          items.map((n) => (
            <div
              key={n.id}
              className={`flex items-start justify-between gap-2 rounded-xl border p-2.5 ${
                n.read ? 'border-slate-800 bg-slate-950/45' : 'border-cyan-400/35 bg-cyan-500/10'
              }`}
            >
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="rounded bg-slate-900 px-1.5 py-0.5 font-mono-tech text-[10px] text-cyan-300">
                    {n.priority}
                  </span>
                  <span className="font-semibold text-slate-100">{n.title}</span>
                  {n.suppressed_quiet ? (
                    <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-200">quiet</span>
                  ) : null}
                </div>
                <p className="mt-0.5 text-[11px] text-slate-300">{n.message}</p>
              </div>
              <button
                type="button"
                onClick={() => onDelete(n.id)}
                className="rounded p-1 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))
        )}
      </div>
    </div>
  )
}
