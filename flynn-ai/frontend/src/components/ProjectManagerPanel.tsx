import { useState, type FormEvent } from 'react'
import { FolderPlus, FolderSearch, Loader2, RefreshCw, ScanSearch, Trash2, Wrench } from 'lucide-react'
import type { DevProject, ToolchainInfo } from '../types/flynn'

interface ProjectManagerPanelProps {
  projects: DevProject[]
  selectedProjectId: number | null
  toolchain: ToolchainInfo | null
  busy: boolean
  onSelectProject: (id: number) => void
  onCreateProject: (payload: {
    name: string
    stack: 'react-ts-tailwind' | 'python-fastapi' | 'node-express' | 'php-laravel' | 'blank'
    description: string
    initialize_git: boolean
  }) => void
  onRegisterProject: (path: string, name?: string) => void
  onAnalyzeProject: (id: number) => void
  onUnregisterProject: (id: number) => void
  onRefreshToolchain: () => void
}

export function ProjectManagerPanel({
  projects,
  selectedProjectId,
  toolchain,
  busy,
  onSelectProject,
  onCreateProject,
  onRegisterProject,
  onAnalyzeProject,
  onUnregisterProject,
  onRefreshToolchain,
}: ProjectManagerPanelProps) {
  const [mode, setMode] = useState<'none' | 'create' | 'register'>('none')
  const [name, setName] = useState('')
  const [stack, setStack] = useState<'react-ts-tailwind' | 'python-fastapi' | 'node-express' | 'php-laravel' | 'blank'>(
    'react-ts-tailwind',
  )
  const [description, setDescription] = useState('')
  const [regPath, setRegPath] = useState('')
  const [regName, setRegName] = useState('')
  const [initGit, setInitGit] = useState(true)

  const handleCreate = (e: FormEvent) => {
    e.preventDefault()
    if (!name.trim()) return
    onCreateProject({ name: name.trim(), stack, description: description.trim(), initialize_git: initGit })
    setName('')
    setDescription('')
    setMode('none')
  }

  const handleRegister = (e: FormEvent) => {
    e.preventDefault()
    if (!regPath.trim()) return
    onRegisterProject(regPath.trim(), regName.trim() || undefined)
    setRegPath('')
    setRegName('')
    setMode('none')
  }

  const installedTools = toolchain ? Object.values(toolchain.tools).filter((t) => t.installed) : []
  const missingTools = toolchain ? Object.values(toolchain.tools).filter((t) => !t.installed) : []

  return (
    <div className="space-y-3 rounded-xl border border-cyan-500/20 bg-slate-950/70 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Wrench className="h-4 w-4 text-cyan-400" />
          <span className="text-xs font-semibold uppercase tracking-[0.16em] text-cyan-200">
            Project Manager
          </span>
          {toolchain ? (
            <span className="rounded-full border border-cyan-500/25 bg-slate-900 px-2 py-0.5 font-mono-tech text-[10px] text-cyan-300">
              {toolchain.installed_count}/{toolchain.total_count} tools installed
            </span>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => setMode(mode === 'create' ? 'none' : 'create')}
            className="inline-flex items-center gap-1 rounded-lg border border-cyan-400/35 bg-cyan-500/15 px-2 py-1 text-[11px] font-medium text-cyan-100 hover:bg-cyan-500/25"
          >
            <FolderPlus className="h-3 w-3" />
            New Project
          </button>
          <button
            type="button"
            onClick={() => setMode(mode === 'register' ? 'none' : 'register')}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-200 hover:border-cyan-400/40"
          >
            <FolderSearch className="h-3 w-3" />
            Register Folder
          </button>
          {selectedProjectId ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => onAnalyzeProject(selectedProjectId)}
              className="inline-flex items-center gap-1 rounded-lg border border-blue-400/35 bg-blue-500/15 px-2 py-1 text-[11px] text-blue-100 hover:bg-blue-500/25 disabled:opacity-50"
            >
              {busy ? <Loader2 className="h-3 w-3 animate-spin" /> : <ScanSearch className="h-3 w-3" />}
              Analyze
            </button>
          ) : null}
          <button
            type="button"
            onClick={onRefreshToolchain}
            title="Re-detect installed Windows tools"
            className="inline-flex items-center rounded-lg border border-slate-700 bg-slate-900 p-1 text-slate-400 hover:text-cyan-200"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Create form */}
      {mode === 'create' ? (
        <form onSubmit={handleCreate} className="grid gap-2 rounded-xl border border-cyan-500/20 bg-slate-900/80 p-3 sm:grid-cols-2">
          <input
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Project name (e.g. Portfolio App)"
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400"
          />
          <select
            value={stack}
            onChange={(e) => setStack(e.target.value as typeof stack)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400"
          >
            <option value="react-ts-tailwind">React + TypeScript + Tailwind</option>
            <option value="python-fastapi">Python + FastAPI</option>
            <option value="node-express">Node.js + Express</option>
            <option value="php-laravel">PHP + Laravel Skeleton</option>
            <option value="blank">Blank Workspace</option>
          </select>
          <input
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Short description (optional)"
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400 sm:col-span-2"
          />
          <div className="flex items-center justify-between sm:col-span-2">
            <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-300">
              <input
                type="checkbox"
                checked={initGit}
                onChange={(e) => setInitGit(e.target.checked)}
                className="accent-cyan-400"
              />
              Initialize Git repository
            </label>
            <button
              type="submit"
              disabled={busy}
              className="flynn-btn-primary rounded-lg px-3 py-1 text-[11px] font-semibold text-white disabled:opacity-50"
            >
              Create Workspace
            </button>
          </div>
        </form>
      ) : null}

      {/* Register existing folder form */}
      {mode === 'register' ? (
        <form onSubmit={handleRegister} className="grid gap-2 rounded-xl border border-cyan-500/20 bg-slate-900/80 p-3 sm:grid-cols-3">
          <input
            required
            value={regPath}
            onChange={(e) => setRegPath(e.target.value)}
            placeholder="Absolute path (e.g. J:\Projects\my-app)"
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400 sm:col-span-2"
          />
          <input
            value={regName}
            onChange={(e) => setRegName(e.target.value)}
            placeholder="Label (optional)"
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400"
          />
          <div className="flex justify-end sm:col-span-3">
            <button
              type="submit"
              disabled={busy}
              className="flynn-btn-primary rounded-lg px-3 py-1 text-[11px] font-semibold text-white disabled:opacity-50"
            >
              Register Authorized Path
            </button>
          </div>
        </form>
      ) : null}

      {/* Project list chips */}
      {projects.length === 0 ? (
        <p className="text-[11px] text-slate-400">
          No registered projects yet. Create a new project or register an existing local workspace folder.
        </p>
      ) : (
        <div className="flex flex-wrap gap-1.5">
          {projects.map((p) => {
            const active = p.id === selectedProjectId
            return (
              <div
                key={p.id}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-2.5 py-1.5 text-[11px] transition ${
                  active
                    ? 'border-cyan-400/55 bg-cyan-500/15 text-cyan-100'
                    : 'border-slate-800 bg-slate-900/70 text-slate-300 hover:border-cyan-500/35'
                }`}
              >
                <button type="button" onClick={() => onSelectProject(p.id)} className="text-left">
                  <span className="font-semibold">{p.name}</span>
                  <span className="ml-1.5 font-mono-tech text-[10px] text-cyan-300/80">
                    {p.language} · {p.framework}
                  </span>
                </button>
                <button
                  type="button"
                  title="Unregister from FLYNN (keeps files on disk)"
                  onClick={() => onUnregisterProject(p.id)}
                  className="text-slate-500 hover:text-rose-300"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            )
          })}
        </div>
      )}

      {/* Detected toolchain strip */}
      {toolchain ? (
        <div className="flex flex-wrap gap-1 pt-1">
          {installedTools.map((t) => (
            <span
              key={t.id}
              title={t.version || t.path || ''}
              className="rounded-md border border-emerald-500/25 bg-emerald-500/10 px-1.5 py-0.5 font-mono-tech text-[10px] text-emerald-300"
            >
              {t.id}
            </span>
          ))}
          {missingTools.map((t) => (
            <span
              key={t.id}
              title="Not installed / not in PATH"
              className="rounded-md border border-slate-800 bg-slate-900/60 px-1.5 py-0.5 font-mono-tech text-[10px] text-slate-500 line-through"
            >
              {t.id}
            </span>
          ))}
        </div>
      ) : null}
    </div>
  )
}
