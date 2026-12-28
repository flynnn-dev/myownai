import { useState, type FormEvent } from 'react'
import { GitBranch, GitCommit, Loader2, RefreshCw, Shield, Upload } from 'lucide-react'
import type { GitDiffResponse, GitStatusResponse } from '../types/flynn'

interface GitManagerPanelProps {
  status: GitStatusResponse | null
  diff: GitDiffResponse | null
  busy: boolean
  onRefresh: () => void
  onLoadDiff: (staged: boolean) => void
  onCheckpoint: () => void
  onCreateBranch: (name: string) => void
  onCommit: (message: string, approved: boolean) => void
  onPush: (approved: boolean) => void
}

export function GitManagerPanel({
  status,
  diff,
  busy,
  onRefresh,
  onLoadDiff,
  onCheckpoint,
  onCreateBranch,
  onCommit,
  onPush,
}: GitManagerPanelProps) {
  const [branchName, setBranchName] = useState('')
  const [commitMsg, setCommitMsg] = useState('')
  const [confirmCommit, setConfirmCommit] = useState(false)
  const [confirmPush, setConfirmPush] = useState(false)

  const handleBranch = (e: FormEvent) => {
    e.preventDefault()
    if (!branchName.trim()) return
    onCreateBranch(branchName.trim())
    setBranchName('')
  }

  if (!status || !status.is_repo) {
    return (
      <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/75 p-4 text-center text-xs text-slate-400">
        <GitBranch className="mx-auto h-5 w-5 text-slate-600" />
        <p>This workspace is not currently a Git repository.</p>
        <button
          type="button"
          onClick={onRefresh}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1 text-[11px] text-cyan-200"
        >
          Re-check
        </button>
      </div>
    )
  }

  return (
    <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/75 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <GitBranch className="h-4 w-4 text-cyan-400" />
          <span className="text-xs font-semibold uppercase tracking-[0.15em] text-cyan-200">
            Git Manager
          </span>
          <span className="rounded-full border border-cyan-400/35 bg-cyan-500/15 px-2 py-0.5 font-mono-tech text-[10px] text-cyan-200">
            {status.branch || 'HEAD'}
          </span>
          <span
            className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
              status.dirty
                ? 'border-amber-400/40 bg-amber-500/10 text-amber-200'
                : 'border-emerald-400/40 bg-emerald-500/10 text-emerald-300'
            }`}
          >
            {status.dirty ? 'Uncommitted changes' : 'Clean'}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            disabled={busy}
            onClick={onCheckpoint}
            className="inline-flex items-center gap-1 rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-2 py-1 text-[10px] text-cyan-200 hover:bg-cyan-500/20"
          >
            <Shield className="h-3 w-3" />
            Checkpoint
          </button>
          <button
            type="button"
            onClick={() => onLoadDiff(false)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-[10px] text-slate-200 hover:border-cyan-400/40"
          >
            View Diff
          </button>
          <button
            type="button"
            onClick={onRefresh}
            className="rounded-lg border border-slate-700 bg-slate-900 p-1 text-slate-400 hover:text-cyan-200"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* File buckets */}
      <div className="grid gap-2 sm:grid-cols-3">
        {[
          { label: 'Staged', items: status.staged, cls: 'text-emerald-300' },
          { label: 'Modified', items: status.modified, cls: 'text-amber-300' },
          { label: 'Untracked', items: status.untracked, cls: 'text-cyan-300' },
        ].map((b) => (
          <div key={b.label} className="rounded-lg border border-slate-800 bg-slate-900/50 p-2">
            <div className={`text-[10px] font-semibold uppercase ${b.cls}`}>
              {b.label} ({b.items.length})
            </div>
            <div className="mt-1 max-h-20 overflow-y-auto font-mono-tech text-[10px] text-slate-400">
              {b.items.length === 0 ? 'None' : b.items.map((f) => <div key={f}>{f}</div>)}
            </div>
          </div>
        ))}
      </div>

      {/* Branch + Commit/Push controls */}
      <div className="grid gap-2 sm:grid-cols-2">
        <form onSubmit={handleBranch} className="flex gap-1.5">
          <input
            value={branchName}
            onChange={(e) => setBranchName(e.target.value)}
            placeholder="New branch (e.g. feat/auth)"
            className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-[11px] text-slate-100 outline-none focus:border-cyan-400"
          />
          <button
            type="submit"
            disabled={busy || !branchName.trim()}
            className="rounded-lg border border-cyan-500/35 bg-cyan-500/15 px-2.5 py-1 text-[11px] text-cyan-100 disabled:opacity-45"
          >
            Branch
          </button>
        </form>

        <div className="flex gap-1.5">
          <input
            value={commitMsg}
            onChange={(e) => setCommitMsg(e.target.value)}
            placeholder="Commit message..."
            className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-[11px] text-slate-100 outline-none focus:border-cyan-400"
          />
          <button
            type="button"
            disabled={busy || !commitMsg.trim()}
            onClick={() => setConfirmCommit(true)}
            className="inline-flex items-center gap-1 rounded-lg border border-amber-400/40 bg-amber-500/15 px-2.5 py-1 text-[11px] text-amber-100 disabled:opacity-45"
          >
            <GitCommit className="h-3 w-3" />
            Commit
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => setConfirmPush(true)}
            className="inline-flex items-center gap-1 rounded-lg border border-rose-400/40 bg-rose-500/15 px-2.5 py-1 text-[11px] text-rose-100 disabled:opacity-45"
          >
            {busy ? <Loader2 className="h-3 w-3 animate-spin" /> : <Upload className="h-3 w-3" />}
            Push
          </button>
        </div>
      </div>

      {/* Explicit approval strips */}
      {confirmCommit ? (
        <div className="flex items-center justify-between gap-2 rounded-lg border border-amber-400/45 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-100">
          <span>Approve committing non-secret changes with message: &ldquo;{commitMsg}&rdquo;?</span>
          <div className="flex gap-2">
            <button type="button" onClick={() => setConfirmCommit(false)} className="text-slate-300">
              Cancel
            </button>
            <button
              type="button"
              onClick={() => {
                onCommit(commitMsg.trim(), true)
                setCommitMsg('')
                setConfirmCommit(false)
              }}
              className="rounded bg-amber-500/30 px-2 py-0.5 font-semibold"
            >
              Approve Commit
            </button>
          </div>
        </div>
      ) : null}

      {confirmPush ? (
        <div className="flex items-center justify-between gap-2 rounded-lg border border-rose-400/45 bg-rose-500/10 px-3 py-2 text-[11px] text-rose-100">
          <span>Approve pushing branch &lsquo;{status.branch}&rsquo; to remote origin (non-force)?</span>
          <div className="flex gap-2">
            <button type="button" onClick={() => setConfirmPush(false)} className="text-slate-300">
              Cancel
            </button>
            <button
              type="button"
              onClick={() => {
                onPush(true)
                setConfirmPush(false)
              }}
              className="rounded bg-rose-500/30 px-2 py-0.5 font-semibold"
            >
              Approve Push
            </button>
          </div>
        </div>
      ) : null}

      {/* Diff viewer */}
      {diff && diff.diff ? (
        <pre className="max-h-48 overflow-auto rounded-lg bg-black/50 p-2.5 font-mono-tech text-[10px] leading-relaxed">
          {diff.diff.split('\n').map((line, i) => (
            <div
              key={i}
              className={
                line.startsWith('+') && !line.startsWith('+++')
                  ? 'text-emerald-300'
                  : line.startsWith('-') && !line.startsWith('---')
                    ? 'text-rose-300'
                    : line.startsWith('@@')
                      ? 'text-cyan-300'
                      : 'text-slate-400'
              }
            >
              {line}
            </div>
          ))}
        </pre>
      ) : null}

      {/* Commit history */}
      {status.recent_commits.length > 0 ? (
        <div className="max-h-36 space-y-1 overflow-y-auto">
          {status.recent_commits.map((c) => (
            <div key={c.hash} className="flex items-center justify-between gap-2 text-[11px]">
              <div className="min-w-0 truncate">
                <span className="mr-2 font-mono-tech text-[10px] text-cyan-400">{c.short_hash}</span>
                <span className="text-slate-200">{c.message}</span>
              </div>
              <span className="shrink-0 text-[10px] text-slate-500">{c.author}</span>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  )
}
