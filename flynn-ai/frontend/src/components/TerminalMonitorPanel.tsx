import { useState, type FormEvent } from 'react'
import { AlertTriangle, Loader2, Play, Square, Terminal } from 'lucide-react'
import type { DevCommandRecord } from '../types/flynn'

interface TerminalMonitorPanelProps {
  commands: DevCommandRecord[]
  liveOutput: Record<string, string>
  busy: boolean
  pendingApproval: { command: string; message: string; riskLevel: number } | null
  onRunCommand: (command: string, approved: boolean) => void
  onCancelCommand: (commandId: string) => void
  onDismissApproval: () => void
}

const QUICK_COMMANDS = ['git status', 'python --version', 'npm run typecheck', 'npm run build', 'npm run test']

export function TerminalMonitorPanel({
  commands,
  liveOutput,
  busy,
  pendingApproval,
  onRunCommand,
  onCancelCommand,
  onDismissApproval,
}: TerminalMonitorPanelProps) {
  const [cmdInput, setCmdInput] = useState('')
  const latest = commands[0] ?? null
  const isRunning = latest?.status === 'running'
  const activeOutput = latest
    ? liveOutput[latest.command_id] ||
      [latest.stdout, latest.stderr].filter(Boolean).join('\n') ||
      '(no output)'
    : ''

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (!cmdInput.trim() || busy) return
    onRunCommand(cmdInput.trim(), false)
    setCmdInput('')
  }

  return (
    <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/75 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Terminal className="h-4 w-4 text-cyan-400" />
          <span className="text-xs font-semibold uppercase tracking-[0.15em] text-cyan-200">
            Controlled Terminal
          </span>
        </div>
        <div className="flex flex-wrap gap-1">
          {QUICK_COMMANDS.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => setCmdInput(q)}
              className="rounded-md border border-slate-800 bg-slate-900 px-2 py-0.5 font-mono-tech text-[10px] text-slate-300 hover:border-cyan-500/40"
            >
              {q}
            </button>
          ))}
        </div>
      </div>

      <form onSubmit={handleSubmit} className="flex gap-2">
        <input
          value={cmdInput}
          onChange={(e) => setCmdInput(e.target.value)}
          placeholder="Approved dev command (e.g. git status, npm run build, python -m unittest discover)"
          className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 font-mono-tech text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-cyan-400"
        />
        <button
          type="submit"
          disabled={busy || !cmdInput.trim()}
          className="flynn-btn-primary inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold text-white disabled:opacity-45"
        >
          {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
          Run
        </button>
      </form>

      {pendingApproval ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs">
          <div className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
            <div>
              <p className="font-semibold text-amber-200">
                Approval Required (Risk Level {pendingApproval.riskLevel})
              </p>
              <p className="text-[11px] text-amber-100/80">{pendingApproval.message}</p>
            </div>
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={onDismissApproval}
              className="rounded-lg border border-slate-600 px-2.5 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={() => onRunCommand(pendingApproval.command, true)}
              className="rounded-lg bg-amber-500/30 border border-amber-400/60 px-2.5 py-1 text-[11px] font-semibold text-amber-100 hover:bg-amber-500/45"
            >
              Approve & Run
            </button>
          </div>
        </div>
      ) : null}

      {/* Latest output viewer */}
      {latest ? (
        <div className="space-y-2 rounded-xl border border-slate-800 bg-black/50 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
            <span className="font-mono-tech text-cyan-300">$ {latest.command_display}</span>
            <div className="flex items-center gap-2 font-mono-tech text-[10px]">
              <span
                className={
                  latest.status === 'completed'
                    ? 'text-emerald-300'
                    : latest.status === 'running'
                      ? 'text-cyan-300 animate-pulse'
                      : 'text-rose-300'
                }
              >
                {latest.status.toUpperCase()}
              </span>
              {latest.exit_code !== null ? <span className="text-slate-400">exit={latest.exit_code}</span> : null}
              <span className="text-slate-500">{latest.duration_ms}ms</span>
              {isRunning ? (
                <button
                  type="button"
                  onClick={() => onCancelCommand(latest.command_id)}
                  className="inline-flex items-center gap-1 rounded bg-rose-500/20 px-1.5 py-0.5 text-rose-200"
                >
                  <Square className="h-2.5 w-2.5" />
                  Stop
                </button>
              ) : null}
            </div>
          </div>
          <pre className="max-h-56 overflow-auto whitespace-pre-wrap font-mono-tech text-[11px] leading-relaxed text-slate-200">
            {activeOutput}
          </pre>
        </div>
      ) : (
        <p className="py-4 text-center text-xs text-slate-500">
          No commands run in this project yet. Shell chaining (&amp;&amp;, |, ;) and destructive commands are blocked.
        </p>
      )}

      {/* Recent history */}
      {commands.length > 1 ? (
        <div className="max-h-36 space-y-1 overflow-y-auto">
          {commands.slice(1, 10).map((c) => (
            <div
              key={c.command_id}
              className="flex items-center justify-between gap-2 rounded-lg border border-slate-800/80 bg-slate-900/50 px-2.5 py-1 text-[10px] font-mono-tech"
            >
              <span className="truncate text-slate-300">{c.command_display}</span>
              <span className={c.status === 'completed' ? 'text-emerald-400' : 'text-amber-300'}>
                {c.status} ({c.exit_code ?? '—'})
              </span>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  )
}
