import { useState, type FormEvent } from 'react'
import { CalendarClock, Pause, Play, Plus, Trash2 } from 'lucide-react'
import type { ScheduledTaskItem } from '../types/flynn'

interface SchedulerPanelProps {
  tasks: ScheduledTaskItem[]
  busy: boolean
  onCreate: (payload: {
    name: string
    schedule_type: 'once' | 'daily' | 'weekly' | 'monthly' | 'custom_interval'
    schedule_config: Record<string, unknown>
    timezone: string
    instruction: string
    requires_approval: boolean
  }) => void
  onTogglePause: (id: number, status: 'active' | 'paused') => void
  onRunNow: (id: number) => void
  onDelete: (id: number) => void
}

export function SchedulerPanel({
  tasks,
  busy,
  onCreate,
  onTogglePause,
  onRunNow,
  onDelete,
}: SchedulerPanelProps) {
  const [name, setName] = useState('')
  const [instruction, setInstruction] = useState('')
  const [stype, setStype] = useState<'once' | 'daily' | 'weekly' | 'monthly' | 'custom_interval'>('daily')
  const [hour, setHour] = useState(8)
  const [tz, setTz] = useState('Asia/Manila')

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (!name.trim()) return
    const cfg = stype === 'custom_interval' ? { interval_minutes: 60 } : { hour, minute: 0 }
    onCreate({
      name: name.trim(),
      schedule_type: stype,
      schedule_config: cfg,
      timezone: tz.trim() || 'UTC',
      instruction: instruction.trim() || name.trim(),
      requires_approval: true,
    })
    setName('')
    setInstruction('')
  }

  return (
    <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/75 p-3">
      <div className="flex items-center gap-2">
        <CalendarClock className="h-4 w-4 text-cyan-400" />
        <span className="text-xs font-semibold uppercase tracking-[0.15em] text-cyan-200">
          Task Scheduler
        </span>
      </div>

      <form onSubmit={handleSubmit} className="grid gap-2 rounded-xl border border-slate-800 bg-slate-900/60 p-3 sm:grid-cols-2">
        <input
          required
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Schedule name (e.g. Morning Backup Reminder)"
          className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400"
        />
        <select
          value={stype}
          onChange={(e) => setStype(e.target.value as typeof stype)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400"
        >
          <option value="once">One-time</option>
          <option value="daily">Daily</option>
          <option value="weekly">Weekly</option>
          <option value="monthly">Monthly</option>
          <option value="custom_interval">Custom Interval (60m)</option>
        </select>
        <input
          value={instruction}
          onChange={(e) => setInstruction(e.target.value)}
          placeholder="Automation instruction (queued safely for approval)"
          className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400 sm:col-span-2"
        />
        <div className="flex items-center gap-2">
          <input
            type="number"
            min={0}
            max={23}
            value={hour}
            onChange={(e) => setHour(Number(e.target.value))}
            className="w-20 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-slate-100"
            title="Hour (0-23)"
          />
          <input
            value={tz}
            onChange={(e) => setTz(e.target.value)}
            placeholder="Timezone"
            className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-slate-100"
          />
        </div>
        <div className="flex justify-end">
          <button
            type="submit"
            disabled={busy}
            className="flynn-btn-primary inline-flex items-center gap-1 rounded-lg px-3 py-1 text-[11px] font-semibold text-white"
          >
            <Plus className="h-3 w-3" />
            Schedule
          </button>
        </div>
      </form>

      {tasks.length === 0 ? (
        <p className="py-4 text-center text-xs text-slate-500">No scheduled or recurring tasks yet.</p>
      ) : (
        <div className="space-y-2">
          {tasks.map((t) => (
            <div key={t.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-900/60 p-2.5 text-xs">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-slate-100">{t.name}</span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono-tech text-[10px] text-cyan-300">
                    {t.schedule_type}
                  </span>
                  <span className="font-mono-tech text-[10px] text-slate-400">{t.timezone}</span>
                  <span className={`text-[10px] ${t.status === 'active' ? 'text-emerald-300' : 'text-amber-300'}`}>
                    {t.status}
                  </span>
                </div>
                <p className="text-[10px] text-slate-400">
                  Next: {t.next_run_at ? new Date(t.next_run_at).toLocaleString() : '—'} · Runs: {t.run_count}
                </p>
                {t.last_result ? <p className="text-[10px] text-cyan-300/85">{t.last_result}</p> : null}
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onRunNow(t.id)}
                  className="inline-flex items-center gap-1 rounded-lg border border-cyan-500/35 bg-cyan-500/15 px-2 py-1 text-[10px] text-cyan-100"
                >
                  <Play className="h-3 w-3" />
                  Run
                </button>
                <button
                  type="button"
                  onClick={() => onTogglePause(t.id, t.status === 'active' ? 'paused' : 'active')}
                  className="rounded-lg border border-slate-700 bg-slate-900 p-1 text-slate-300"
                >
                  {t.status === 'active' ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                </button>
                <button
                  type="button"
                  onClick={() => onDelete(t.id)}
                  className="rounded-lg border border-slate-700 bg-slate-900 p-1 text-rose-300"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
