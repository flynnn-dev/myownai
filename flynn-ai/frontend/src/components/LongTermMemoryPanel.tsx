import { useState } from 'react'
import { Check, Download, Plus, Search, Trash2 } from 'lucide-react'
import type { LongTermMemoryEntry } from '../types/flynn'

interface LongTermMemoryPanelProps {
  items: LongTermMemoryEntry[]
  categories: string[]
  onSearch: (q: string, category: string) => void
  onCreate: (category: string, title: string, content: string) => void
  onApprove: (id: number) => void
  onDelete: (id: number) => void
  onExport: (fmt: 'json' | 'markdown') => void
}

export function LongTermMemoryPanel({
  items,
  categories,
  onSearch,
  onCreate,
  onApprove,
  onDelete,
  onExport,
}: LongTermMemoryPanelProps) {
  const [query, setQuery] = useState('')
  const [cat, setCat] = useState('')
  const [newCat, setNewCat] = useState('user_preference')
  const [newTitle, setNewTitle] = useState('')
  const [newContent, setNewContent] = useState('')

  return (
    <div className="space-y-3.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-cyan-50">Long-Term Memory Center</h3>
          <p className="text-[11px] text-slate-400">
            Semantic + keyword retrieval with conflict detection, approval gates, and secret blocking.
          </p>
        </div>
        <div className="flex gap-1.5">
          <button
            type="button"
            onClick={() => onExport('json')}
            className="inline-flex items-center gap-1 rounded-lg border border-cyan-500/25 bg-slate-900 px-2.5 py-1 text-[11px] text-cyan-200"
          >
            <Download className="h-3 w-3" />
            Export JSON
          </button>
          <button
            type="button"
            onClick={() => onExport('markdown')}
            className="inline-flex items-center gap-1 rounded-lg border border-cyan-500/25 bg-slate-900 px-2.5 py-1 text-[11px] text-cyan-200"
          >
            <Download className="h-3 w-3" />
            Export MD
          </button>
        </div>
      </div>

      {/* Search */}
      <div className="flex flex-wrap gap-2">
        <select
          value={cat}
          onChange={(e) => {
            setCat(e.target.value)
            onSearch(query, e.target.value)
          }}
          className="rounded-lg border border-cyan-500/25 bg-slate-900 px-2 py-1.5 text-[11px] text-slate-100"
        >
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search memories semantically..."
          className="flex-1 rounded-lg border border-cyan-500/25 bg-slate-900 px-2.5 py-1.5 text-[11px] text-slate-100"
        />
        <button
          type="button"
          onClick={() => onSearch(query, cat)}
          className="inline-flex items-center gap-1 rounded-lg border border-cyan-400/35 bg-cyan-500/15 px-3 py-1.5 text-cyan-100"
        >
          <Search className="h-3.5 w-3.5" />
          Search
        </button>
      </div>

      {/* Add Entry */}
      <div className="grid grid-cols-1 gap-2 rounded-xl border border-cyan-500/15 bg-slate-950/60 p-2.5 sm:grid-cols-12">
        <select
          value={newCat}
          onChange={(e) => setNewCat(e.target.value)}
          className="rounded-lg border border-cyan-500/20 bg-slate-900 px-2 py-1 text-[11px] text-slate-100 sm:col-span-3"
        >
          {categories.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <input
          value={newTitle}
          onChange={(e) => setNewTitle(e.target.value)}
          placeholder="Title..."
          className="rounded-lg border border-cyan-500/20 bg-slate-900 px-2 py-1 text-[11px] text-slate-100 sm:col-span-3"
        />
        <input
          value={newContent}
          onChange={(e) => setNewContent(e.target.value)}
          placeholder="Content (no secrets/keys)..."
          className="rounded-lg border border-cyan-500/20 bg-slate-900 px-2 py-1 text-[11px] text-slate-100 sm:col-span-4"
        />
        <button
          type="button"
          disabled={!newTitle.trim() || !newContent.trim()}
          onClick={() => {
            onCreate(newCat, newTitle.trim(), newContent.trim())
            setNewTitle('')
            setNewContent('')
          }}
          className="flynn-btn-primary inline-flex items-center justify-center gap-1 rounded-lg px-2 py-1 font-medium text-white disabled:opacity-45 sm:col-span-2"
        >
          <Plus className="h-3.5 w-3.5" />
          Save
        </button>
      </div>

      {/* Entries */}
      <div className="max-h-72 space-y-1.5 overflow-y-auto">
        {items.length === 0 ? (
          <p className="text-[11px] text-slate-500">No long-term memories stored yet.</p>
        ) : (
          items.map((m) => (
            <div key={m.id} className="flex items-start justify-between gap-2 rounded-xl border border-cyan-500/15 bg-slate-950/70 p-2.5">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="rounded bg-cyan-500/15 px-1.5 py-0.5 font-mono-tech text-[10px] text-cyan-300">
                    {m.category}
                  </span>
                  <span className="font-semibold text-slate-100">{m.title}</span>
                  {!m.approved ? (
                    <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-200">Pending approval</span>
                  ) : null}
                  {m.conflict_of_id ? (
                    <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] text-rose-200">Conflict #{m.conflict_of_id}</span>
                  ) : null}
                </div>
                <p className="mt-1 text-[11px] text-slate-300">{m.content}</p>
              </div>
              <div className="flex shrink-0 items-center gap-1">
                {!m.approved ? (
                  <button
                    type="button"
                    onClick={() => onApprove(m.id)}
                    className="rounded p-1 text-emerald-300 hover:bg-emerald-500/20"
                    title="Approve memory"
                  >
                    <Check className="h-3.5 w-3.5" />
                  </button>
                ) : null}
                <button
                  type="button"
                  onClick={() => onDelete(m.id)}
                  className="rounded p-1 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"
                  title="Delete memory"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  )
}
