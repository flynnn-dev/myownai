import { useEffect, useState, type FormEvent } from 'react'
import { FileCode2, FilePlus, Folder, FolderPlus, Lock, Save, Search } from 'lucide-react'
import type { CodeChangeItem, ProjectFileData, ProjectTreeNode } from '../types/flynn'

interface CodeEditorPanelProps {
  tree: ProjectTreeNode[]
  recentChanges: CodeChangeItem[]
  activeFile: ProjectFileData | null
  searchResults: Array<{ rel_path: string; line: number; preview: string }>
  busy: boolean
  onSelectFile: (relPath: string) => void
  onSaveFile: (relPath: string, content: string) => void
  onCreateFile: (relPath: string, content: string) => void
  onCreateFolder: (relPath: string) => void
  onSearchCode: (query: string) => void
}

function TreeBranch({
  nodes,
  activePath,
  onSelect,
  depth = 0,
}: {
  nodes: ProjectTreeNode[]
  activePath: string | null
  onSelect: (path: string) => void
  depth?: number
}) {
  return (
    <ul className="space-y-0.5">
      {nodes.map((node) => (
        <li key={node.path}>
          {node.type === 'directory' ? (
            <div>
              <div
                className="flex items-center gap-1.5 rounded px-1.5 py-1 text-[11px] text-slate-300"
                style={{ paddingLeft: `${depth * 10 + 6}px` }}
              >
                <Folder className="h-3 w-3 shrink-0 text-cyan-400/80" />
                <span className="truncate font-medium">{node.name}</span>
              </div>
              {node.children ? (
                <TreeBranch nodes={node.children} activePath={activePath} onSelect={onSelect} depth={depth + 1} />
              ) : null}
            </div>
          ) : (
            <button
              type="button"
              disabled={node.restricted}
              onClick={() => onSelect(node.path)}
              style={{ paddingLeft: `${depth * 10 + 6}px` }}
              className={`flex w-full items-center gap-1.5 rounded px-1.5 py-1 text-left text-[11px] transition ${
                node.restricted
                  ? 'cursor-not-allowed text-slate-600'
                  : activePath === node.path
                    ? 'bg-cyan-500/20 text-cyan-100'
                    : 'text-slate-400 hover:bg-slate-800/80 hover:text-slate-100'
              }`}
            >
              {node.restricted ? (
                <Lock className="h-3 w-3 shrink-0 text-amber-500/70" />
              ) : (
                <FileCode2 className="h-3 w-3 shrink-0 text-slate-500" />
              )}
              <span className="truncate">{node.name}</span>
            </button>
          )}
        </li>
      ))}
    </ul>
  )
}

export function CodeEditorPanel({
  tree,
  recentChanges,
  activeFile,
  searchResults,
  busy,
  onSelectFile,
  onSaveFile,
  onCreateFile,
  onCreateFolder,
  onSearchCode,
}: CodeEditorPanelProps) {
  const [draft, setDraft] = useState('')
  const [searchQuery, setSearchQuery] = useState('')
  const [newPath, setNewPath] = useState('')
  const [createMode, setCreateMode] = useState<'none' | 'file' | 'folder'>('none')
  const [showDiff, setShowDiff] = useState(false)

  useEffect(() => {
    setDraft(activeFile?.content ?? '')
    setShowDiff(false)
  }, [activeFile?.rel_path, activeFile?.sha256])

  const dirty = activeFile ? draft !== activeFile.content : false
  const latestDiff = recentChanges.find((c) => c.rel_path === activeFile?.rel_path)?.diff_text ?? ''

  const handleSearch = (e: FormEvent) => {
    e.preventDefault()
    onSearchCode(searchQuery.trim())
  }

  const handleCreate = (e: FormEvent) => {
    e.preventDefault()
    const clean = newPath.trim()
    if (!clean) return
    if (createMode === 'file') {
      onCreateFile(clean, '')
    } else if (createMode === 'folder') {
      onCreateFolder(clean)
    }
    setNewPath('')
    setCreateMode('none')
  }

  return (
    <div className="grid gap-3 md:grid-cols-12">
      {/* Left: File Tree & Search */}
      <div className="flex flex-col gap-2 rounded-xl border border-slate-800 bg-slate-950/75 p-2.5 md:col-span-4">
        <form onSubmit={handleSearch} className="flex gap-1">
          <input
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search code..."
            className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-100 outline-none focus:border-cyan-400"
          />
          <button
            type="submit"
            className="rounded-lg border border-slate-700 bg-slate-900 px-2 text-cyan-300 hover:border-cyan-400/50"
          >
            <Search className="h-3 w-3" />
          </button>
        </form>

        <div className="flex gap-1">
          <button
            type="button"
            onClick={() => setCreateMode(createMode === 'file' ? 'none' : 'file')}
            className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg border border-slate-800 bg-slate-900 py-1 text-[10px] text-slate-300 hover:border-cyan-400/40"
          >
            <FilePlus className="h-3 w-3 text-cyan-400" />
            New File
          </button>
          <button
            type="button"
            onClick={() => setCreateMode(createMode === 'folder' ? 'none' : 'folder')}
            className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg border border-slate-800 bg-slate-900 py-1 text-[10px] text-slate-300 hover:border-cyan-400/40"
          >
            <FolderPlus className="h-3 w-3 text-cyan-400" />
            New Folder
          </button>
        </div>

        {createMode !== 'none' ? (
          <form onSubmit={handleCreate} className="flex gap-1">
            <input
              required
              value={newPath}
              onChange={(e) => setNewPath(e.target.value)}
              placeholder={createMode === 'file' ? 'src/helper.ts' : 'src/utils'}
              className="min-w-0 flex-1 rounded-lg border border-cyan-500/40 bg-slate-900 px-2 py-1 text-[11px] text-slate-100 outline-none"
            />
            <button type="submit" className="rounded-lg bg-cyan-500/25 px-2 text-[10px] font-semibold text-cyan-100">
              Add
            </button>
          </form>
        ) : null}

        {searchResults.length > 0 ? (
          <div className="max-h-36 space-y-1 overflow-y-auto rounded-lg border border-cyan-500/20 bg-slate-900/60 p-1.5">
            <div className="flex justify-between text-[10px] text-cyan-300">
              <span>{searchResults.length} match(es)</span>
              <button type="button" onClick={() => onSearchCode('')} className="text-slate-500 hover:text-slate-200">
                Clear
              </button>
            </div>
            {searchResults.map((m, idx) => (
              <button
                key={`${m.rel_path}-${m.line}-${idx}`}
                type="button"
                onClick={() => onSelectFile(m.rel_path)}
                className="block w-full rounded px-1 py-0.5 text-left text-[10px] text-slate-300 hover:bg-slate-800"
              >
                <span className="font-mono-tech text-cyan-300">
                  {m.rel_path}:{m.line}
                </span>{' '}
                <span className="truncate text-slate-400">{m.preview}</span>
              </button>
            ))}
          </div>
        ) : null}

        <div className="max-h-80 overflow-y-auto pr-1">
          {tree.length === 0 ? (
            <p className="py-4 text-center text-[11px] text-slate-500">No files indexed.</p>
          ) : (
            <TreeBranch nodes={tree} activePath={activeFile?.rel_path ?? null} onSelect={onSelectFile} />
          )}
        </div>
      </div>

      {/* Right: Code Editor & Diff View */}
      <div className="flex flex-col gap-2 rounded-xl border border-slate-800 bg-slate-950/75 p-2.5 md:col-span-8">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2">
          <div className="min-w-0">
            <span className="truncate font-mono-tech text-xs text-cyan-200">
              {activeFile ? activeFile.rel_path : 'Select a file to inspect or edit'}
            </span>
            {activeFile ? (
              <span className="ml-2 text-[10px] text-slate-500">
                {activeFile.language} · {activeFile.total_lines} lines
              </span>
            ) : null}
          </div>
          <div className="flex items-center gap-1.5">
            {latestDiff ? (
              <button
                type="button"
                onClick={() => setShowDiff((v) => !v)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-[10px] text-cyan-200 hover:border-cyan-400/50"
              >
                {showDiff ? 'Editor' : 'Last Diff'}
              </button>
            ) : null}
            {activeFile ? (
              <button
                type="button"
                disabled={busy || !dirty}
                onClick={() => onSaveFile(activeFile.rel_path, draft)}
                className="flynn-btn-primary inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-semibold text-white disabled:opacity-40"
              >
                <Save className="h-3 w-3" />
                Save
              </button>
            ) : null}
          </div>
        </div>

        {!activeFile ? (
          <div className="flex h-72 items-center justify-center text-xs text-slate-500">
            Choose any source file from the project tree. Secret files (.env, keys) are automatically restricted.
          </div>
        ) : showDiff ? (
          <pre className="h-80 overflow-auto rounded-lg bg-slate-950 p-3 font-mono-tech text-[11px] leading-relaxed text-slate-200">
            {latestDiff.split('\n').map((line, i) => (
              <div
                key={i}
                className={
                  line.startsWith('+') && !line.startsWith('+++')
                    ? 'bg-emerald-500/15 text-emerald-300'
                    : line.startsWith('-') && !line.startsWith('---')
                      ? 'bg-rose-500/15 text-rose-300'
                      : line.startsWith('@@')
                        ? 'text-cyan-300'
                        : 'text-slate-400'
                }
              >
                {line}
              </div>
            ))}
          </pre>
        ) : (
          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            spellCheck={false}
            className="h-80 w-full resize-none rounded-lg border border-slate-800 bg-slate-950 p-3 font-mono-tech text-[11px] leading-relaxed text-slate-100 outline-none focus:border-cyan-500/50"
          />
        )}
      </div>
    </div>
  )
}
