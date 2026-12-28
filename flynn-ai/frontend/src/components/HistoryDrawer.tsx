import { useState } from 'react'
import { MessageSquare, MessageSquarePlus, Trash2, X } from 'lucide-react'
import type { ConversationSummary } from '../types/flynn'

interface HistoryDrawerProps {
  open: boolean
  conversations: ConversationSummary[]
  activeId: number | null
  onClose: () => void
  onSelect: (id: number) => void
  onNew: () => void
  onDelete: (id: number) => void
  onClearAll: () => void
}

function formatDate(iso: string): string {
  try {
    return new Date(iso).toLocaleString([], {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return iso
  }
}

export function HistoryDrawer({
  open,
  conversations,
  activeId,
  onClose,
  onSelect,
  onNew,
  onDelete,
  onClearAll,
}: HistoryDrawerProps) {
  const [confirmClear, setConfirmClear] = useState(false)

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/75 backdrop-blur-sm"
      onClick={onClose}
    >
      <aside
        className="flynn-panel flex h-full w-full max-w-sm flex-col rounded-none border-l border-cyan-500/25 p-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-cyan-500/15 pb-3">
          <div>
            <h2 className="text-sm font-semibold uppercase tracking-[0.16em] text-cyan-100">
              Conversation Memory
            </h2>
            <p className="text-[11px] text-slate-400">Stored locally in SQLite</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <button
          type="button"
          onClick={() => {
            onNew()
            onClose()
          }}
          className="flynn-btn-primary mt-3 inline-flex items-center justify-center gap-2 rounded-xl px-3 py-2 text-xs font-semibold text-white"
        >
          <MessageSquarePlus className="h-4 w-4" />
          New Conversation
        </button>

        <div className="mt-3 flex-1 space-y-2 overflow-y-auto pr-1">
          {conversations.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
              No saved conversations yet.
            </div>
          ) : (
            conversations.map((conv) => {
              const isActive = conv.id === activeId
              return (
                <div
                  key={conv.id}
                  className={`group flex items-start justify-between gap-2 rounded-xl border p-3 transition ${
                    isActive
                      ? 'border-cyan-400/50 bg-cyan-500/15'
                      : 'border-slate-800/80 bg-slate-950/70 hover:border-cyan-500/30'
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => {
                      onSelect(conv.id)
                      onClose()
                    }}
                    className="min-w-0 flex-1 text-left"
                  >
                    <div className="flex items-center gap-1.5">
                      <MessageSquare className="h-3.5 w-3.5 shrink-0 text-cyan-400" />
                      <span className="truncate text-xs font-medium text-slate-100">
                        {conv.title}
                      </span>
                    </div>
                    <div className="mt-1 flex items-center gap-2 text-[10px] text-slate-400 font-mono-tech">
                      <span>{conv.message_count} msg(s)</span>
                      <span>·</span>
                      <span>{formatDate(conv.updated_at)}</span>
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => onDelete(conv.id)}
                    className="rounded-lg p-1 text-slate-500 opacity-70 transition hover:bg-rose-500/15 hover:text-rose-300 group-hover:opacity-100"
                    title="Delete conversation"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              )
            })
          )}
        </div>

        {conversations.length > 0 ? (
          <div className="border-t border-cyan-500/15 pt-3">
            {confirmClear ? (
              <div className="space-y-2 rounded-xl border border-rose-500/40 bg-rose-950/30 p-3 text-xs">
                <p className="text-rose-200">Delete all saved conversations permanently?</p>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setConfirmClear(false)
                      onClearAll()
                    }}
                    className="flex-1 rounded-lg bg-rose-600 py-1.5 font-semibold text-white hover:bg-rose-500"
                  >
                    Yes, Clear All
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmClear(false)}
                    className="flex-1 rounded-lg border border-slate-700 bg-slate-900 py-1.5 text-slate-300"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setConfirmClear(true)}
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-rose-500/30 bg-rose-500/10 py-2 text-xs font-medium text-rose-300 hover:bg-rose-500/20"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Clear All Conversations
              </button>
            )}
          </div>
        ) : null}
      </aside>
    </div>
  )
}
