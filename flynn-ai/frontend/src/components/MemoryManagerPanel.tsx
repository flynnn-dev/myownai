import { useState, type FormEvent } from 'react'
import { Brain, Clipboard, Plus, Search, Trash2 } from 'lucide-react'
import type { PersonalMemoryItem } from '../types/flynn'

interface MemoryManagerPanelProps {
  items: PersonalMemoryItem[]
  categories: string[]
  clipboardEnabled: boolean
  clipboardResult: string | null
  busy: boolean
  onSearch: (category: string, q: string) => void
  onAdd: (payload: { category: string; title: string; content: string }) => void
  onDelete: (id: number) => void
  onToggleClipboard: (enabled: boolean) => void
  onProcessClipboard: (action: 'summarize' | 'rewrite' | 'translate' | 'format_code' | 'save_snippet') => void
}

export function MemoryManagerPanel({
  items,
  categories,
  clipboardEnabled,
  clipboardResult,
  busy,
  onSearch,
  onAdd,
  onDelete,
  onToggleClipboard,
  onProcessClipboard,
}: MemoryManagerPanelProps) {
  const [catFilter, setCatFilter] = useState('')
  const [searchQ, setSearchQ] = useState('')
  const [newCat, setNewCat] = useState('preference')
  const [newTitle, setNewTitle] = useState('')
  const [newContent, setNewContent] = useState('')

  const handleAdd = (e: FormEvent) => {
    e.preventDefault()
    if (!newTitle.trim() || !newContent.trim()) return
    onAdd({ category: newCat, title: newTitle.trim(), content: newContent.trim() })
    setNewTitle('')
    setNewContent('')
  }

  return (
    <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/75 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Brain className="h-4 w-4 text-cyan-400" />
          <span className="text-xs font-semibold uppercase tracking-[0.15em] text-cyan-200">
            Personal Memory & Clipboard
          </span>
        </div>
        <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-cyan-500/20 bg-slate-900 px-2 py-1 text-[10px] text-slate-300">
          <input
            type="checkbox"
            checked={clipboardEnabled}
            onChange={(e) => onToggleClipboard(e.target.checked)}
            className="accent-cyan-400"
          />
          <Clipboard className="h-3 w-3 text-cyan-400" />
          Clipboard Assistant
        </label>
      </div>

      {clipboardEnabled ? (
        <div className="space-y-2 rounded-xl border border-cyan-500/25 bg-cyan-500/5 p-2.5">
          <div className="flex flex-wrap items-center gap-1.5">
            {(['summarize', 'rewrite', 'translate', 'format_code', 'save_snippet'] as const).map((a) => (
              <button
                key={a}
                type="button"
                disabled={busy}
                onClick={() => onProcessClipboard(a)}
                className="rounded-lg border border-cyan-500/30 bg-slate-900 px-2 py-1 text-[10px] text-cyan-200 hover:bg-cyan-500/20"
              >
                {a.replace('_', ' ')}
              </button>
            ))}
          </div>
          {clipboardResult ? (
            <pre className="max-h-28 overflow-auto whitespace-pre-wrap rounded bg-black/40 p-2 text-[10px] text-slate-200">
              {clipboardResult}
            </pre>
          ) : null}
        </div>
      ) : null}

      <form
        onSubmit={(e) => {
          e.preventDefault()
          onSearch(catFilter, searchQ)
        }}
        className="flex gap-1.5"
      >
        <select
          value={catFilter}
          onChange={(e) => setCatFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-200"
        >
          <option value="">All Categories</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <input
          value={searchQ}
          onChange={(e) => setSearchQ(e.target.value)}
          placeholder="Search memory..."
          className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-100"
        />
        <button type="submit" className="rounded-lg border border-slate-700 px-2 text-cyan-300">
          <Search className="h-3.5 w-3.5" />
        </button>
      </form>

      <form onSubmit={handleAdd} className="grid gap-1.5 sm:grid-cols-4">
        <select
          value={newCat}
          onChange={(e) => setNewCat(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-200"
        >
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <input
          required
          value={newTitle}
          onChange={(e) => setNewTitle(e.target.value)}
          placeholder="Title"
          className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-100"
        />
        <input
          required
          value={newContent}
          onChange={(e) => setNewContent(e.target.value)}
          placeholder="Preference / note (no secrets)"
          className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-100"
        />
        <button
          type="submit"
          disabled={busy}
          className="flynn-btn-primary inline-flex items-center justify-center gap-1 rounded-lg px-2 py-1 text-[11px] font-semibold text-white"
        >
          <Plus className="h-3 w-3" />
          Save
        </button>
      </form>

      <div className="max-h-48 space-y-1.5 overflow-y-auto pr-1">
        {items.length === 0 ? (
          <p className="py-3 text-center text-xs text-slate-500">No saved memory items.</p>
        ) : (
          items.map((it) => (
            <div key={it.id} className="flex items-start justify-between gap-2 rounded-lg border border-slate-800 bg-slate-900/60 p-2 text-[11px]">
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5">
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono-tech text-[9px] text-cyan-300">
                    {it.category}
                  </span>
                  <span className="truncate font-semibold text-slate-100">{it.title}</span>
                </div>
                <p className="mt-0.5 text-[10px] text-slate-400">{it.content}</p>
              </div>
              <button
                type="button"
                onClick={() => onDelete(it.id)}
                className="text-slate-500 hover:text-rose-300"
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
