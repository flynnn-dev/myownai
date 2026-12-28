import { useState, type FormEvent } from 'react'
import { Copy, FolderOpen, FolderTree, Search } from 'lucide-react'
import type { AutomationWorkspaceItem, DuplicateGroup, FileSearchResult } from '../types/flynn'

interface FileManagerPanelProps {
  workspaces: AutomationWorkspaceItem[]
  searchResults: FileSearchResult[]
  duplicates: DuplicateGroup[]
  organizePreview: Array<{ src: string; dst: string; category: string; collision: boolean }> | null
  busy: boolean
  onSearch: (dir: string, q?: string, ext?: string, minSizeMb?: number) => void
  onFindDuplicates: (dir: string) => void
  onPreviewOrganize: (dir: string) => void
  onApplyOrganize: (dir: string) => void
  onAddWorkspace: (path: string) => void
}

function fmtBytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  if (n < 1024 * 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`
  return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`
}

export function FileManagerPanel({
  workspaces,
  searchResults,
  duplicates,
  organizePreview,
  busy,
  onSearch,
  onFindDuplicates,
  onPreviewOrganize,
  onApplyOrganize,
  onAddWorkspace,
}: FileManagerPanelProps) {
  const [directory, setDirectory] = useState('downloads')
  const [query, setQuery] = useState('')
  const [ext, setExt] = useState('')
  const [newWs, setNewWs] = useState('')

  const handleSearch = (e: FormEvent) => {
    e.preventDefault()
    onSearch(directory, query.trim() || undefined, ext.trim() || undefined)
  }

  return (
    <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/75 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <FolderTree className="h-4 w-4 text-cyan-400" />
          <span className="text-xs font-semibold uppercase tracking-[0.15em] text-cyan-200">
            File Manager Agent
          </span>
        </div>
        <span className="text-[10px] text-slate-500">{workspaces.length} approved workspace(s)</span>
      </div>

      <form onSubmit={handleSearch} className="grid gap-2 sm:grid-cols-4">
        <input
          value={directory}
          onChange={(e) => setDirectory(e.target.value)}
          placeholder="downloads / desktop / path"
          className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400 sm:col-span-2"
        />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Filename filter"
          className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400"
        />
        <input
          value={ext}
          onChange={(e) => setExt(e.target.value)}
          placeholder="Ext (e.g. pdf)"
          className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400"
        />
        <div className="flex flex-wrap gap-1.5 sm:col-span-4">
          <button
            type="submit"
            disabled={busy}
            className="flynn-btn-primary inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-semibold text-white"
          >
            <Search className="h-3 w-3" />
            Search
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onFindDuplicates(directory)}
            className="inline-flex items-center gap-1 rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 text-[11px] text-cyan-200"
          >
            <Copy className="h-3 w-3" />
            Find Duplicates
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onPreviewOrganize(directory)}
            className="inline-flex items-center gap-1 rounded-lg border border-amber-500/35 bg-amber-500/10 px-2.5 py-1 text-[11px] text-amber-200"
          >
            <FolderOpen className="h-3 w-3" />
            Preview Organize
          </button>
        </div>
      </form>

      {/* Register new approved workspace */}
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (!newWs.trim()) return
          onAddWorkspace(newWs.trim())
          setNewWs('')
        }}
        className="flex gap-1.5"
      >
        <input
          value={newWs}
          onChange={(e) => setNewWs(e.target.value)}
          placeholder="Approve additional folder path (e.g. D:\Work)"
          className="flex-1 rounded-lg border border-slate-800 bg-slate-900/70 px-2.5 py-1 text-[11px] text-slate-200 outline-none"
        />
        <button type="submit" className="rounded-lg border border-slate-700 px-2.5 py-1 text-[11px] text-cyan-200">
          Approve Folder
        </button>
      </form>

      {organizePreview ? (
        <div className="space-y-2 rounded-xl border border-amber-500/30 bg-amber-500/10 p-2.5 text-[11px]">
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-amber-200">
              Organize Preview: {organizePreview.length} move(s)
            </span>
            {organizePreview.length > 0 ? (
              <button
                type="button"
                disabled={busy}
                onClick={() => onApplyOrganize(directory)}
                className="rounded-lg bg-amber-500/30 px-2.5 py-1 text-[10px] font-semibold text-amber-100"
              >
                Approve & Organize (with backup)
              </button>
            ) : null}
          </div>
          <div className="max-h-28 space-y-0.5 overflow-y-auto font-mono-tech text-[10px] text-amber-100/80">
            {organizePreview.slice(0, 20).map((m, i) => (
              <div key={i}>
                [{m.category}] {m.src.split(/[\\/]/).pop()} → {m.dst}
              </div>
            ))}
          </div>
        </div>
      ) : null}

      {duplicates.length > 0 ? (
        <div className="space-y-1.5 rounded-xl border border-cyan-500/20 bg-slate-900/60 p-2.5 text-[11px]">
          <div className="font-semibold text-cyan-200">{duplicates.length} duplicate group(s)</div>
          {duplicates.slice(0, 6).map((g) => (
            <div key={g.sha256} className="font-mono-tech text-[10px] text-slate-300">
              {g.count}× {fmtBytes(g.size_bytes)}: {g.files.join(' | ')}
            </div>
          ))}
        </div>
      ) : null}

      {searchResults.length > 0 ? (
        <div className="max-h-48 space-y-1 overflow-y-auto">
          {searchResults.slice(0, 40).map((f) => (
            <div key={f.path} className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-900/50 px-2.5 py-1 text-[11px]">
              <span className="truncate font-mono-tech text-slate-200">{f.rel_path}</span>
              <span className="shrink-0 font-mono-tech text-[10px] text-cyan-300">
                {f.category} · {fmtBytes(f.size_bytes)}
              </span>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  )
}
