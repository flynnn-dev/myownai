import { useState, type FormEvent } from 'react'
import { Pause, Play, Plus, Trash2, Workflow } from 'lucide-react'
import type { WorkflowItem } from '../types/flynn'

interface WorkflowBuilderPanelProps {
  workflows: WorkflowItem[]
  busy: boolean
  onCreate: (payload: {
    name: string
    description: string
    trigger_type: string
    steps: Array<{ action_type: string; params: Record<string, unknown>; description: string }>
  }) => void
  onToggleEnabled: (id: number, enabled: boolean) => void
  onRun: (id: number) => void
  onDelete: (id: number) => void
}

export function WorkflowBuilderPanel({
  workflows,
  busy,
  onCreate,
  onToggleEnabled,
  onRun,
  onDelete,
}: WorkflowBuilderPanelProps) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [trigger, setTrigger] = useState('manual')
  const [actionType, setActionType] = useState('list_processes')
  const [paramDir, setParamDir] = useState('downloads')
  const [paramApp, setParamApp] = useState('chrome')

  const handleCreate = (e: FormEvent) => {
    e.preventDefault()
    if (!name.trim()) return
    const params =
      actionType === 'launch_app'
        ? { app: paramApp }
        : actionType === 'list_processes'
          ? { sort_by: 'ram', limit: 15 }
          : { directory: paramDir }
    onCreate({
      name: name.trim(),
      description: description.trim(),
      trigger_type: trigger,
      steps: [{ action_type: actionType, params, description: `${actionType} (${JSON.stringify(params)})` }],
    })
    setName('')
    setDescription('')
  }

  return (
    <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/75 p-3">
      <div className="flex items-center gap-2">
        <Workflow className="h-4 w-4 text-cyan-400" />
        <span className="text-xs font-semibold uppercase tracking-[0.15em] text-cyan-200">
          Workflow Builder
        </span>
      </div>

      <form onSubmit={handleCreate} className="grid gap-2 rounded-xl border border-slate-800 bg-slate-900/60 p-3 sm:grid-cols-2">
        <input
          required
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Workflow name (e.g. Morning Dev Setup)"
          className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400"
        />
        <select
          value={trigger}
          onChange={(e) => setTrigger(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400"
        >
          <option value="manual">Trigger: Manual</option>
          <option value="schedule">Trigger: Schedule</option>
          <option value="file_created">Trigger: File Created</option>
          <option value="file_modified">Trigger: File Modified</option>
          <option value="startup">Trigger: Startup</option>
        </select>
        <select
          value={actionType}
          onChange={(e) => setActionType(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400"
        >
          <option value="list_processes">Action: Check RAM/CPU Processes</option>
          <option value="launch_app">Action: Launch Approved App</option>
          <option value="inventory_files">Action: Inventory Folder</option>
          <option value="find_duplicates">Action: Find Duplicates</option>
          <option value="preview_organize">Action: Preview Organize</option>
        </select>
        {actionType === 'launch_app' ? (
          <select
            value={paramApp}
            onChange={(e) => setParamApp(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400"
          >
            <option value="chrome">Chrome</option>
            <option value="vscode">VS Code</option>
            <option value="notepad">Notepad</option>
            <option value="terminal">Windows Terminal</option>
            <option value="explorer">File Explorer</option>
          </select>
        ) : actionType === 'list_processes' ? (
          <input
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Description (optional)"
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400"
          />
        ) : (
          <input
            value={paramDir}
            onChange={(e) => setParamDir(e.target.value)}
            placeholder="Approved directory (downloads/desktop/path)"
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-400"
          />
        )}
        <div className="flex justify-end sm:col-span-2">
          <button
            type="submit"
            disabled={busy}
            className="flynn-btn-primary inline-flex items-center gap-1 rounded-lg px-3 py-1 text-[11px] font-semibold text-white"
          >
            <Plus className="h-3 w-3" />
            Save Workflow
          </button>
        </div>
      </form>

      {workflows.length === 0 ? (
        <p className="py-4 text-center text-xs text-slate-500">No reusable workflows created yet.</p>
      ) : (
        <div className="space-y-2">
          {workflows.map((wf) => (
            <div key={wf.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-900/60 p-2.5 text-xs">
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-slate-100">{wf.name}</span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono-tech text-[10px] text-cyan-300">
                    {wf.trigger_type}
                  </span>
                  <span className={`text-[10px] ${wf.enabled ? 'text-emerald-300' : 'text-slate-500'}`}>
                    {wf.enabled ? 'Active' : 'Paused'}
                  </span>
                </div>
                <p className="text-[10px] text-slate-400">
                  {wf.steps.length} step(s) · Ran {wf.run_count} time(s)
                </p>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onRun(wf.id)}
                  className="inline-flex items-center gap-1 rounded-lg border border-cyan-500/35 bg-cyan-500/15 px-2 py-1 text-[10px] text-cyan-100"
                >
                  <Play className="h-3 w-3" />
                  Run
                </button>
                <button
                  type="button"
                  onClick={() => onToggleEnabled(wf.id, !wf.enabled)}
                  className="rounded-lg border border-slate-700 bg-slate-900 p-1 text-slate-300"
                  title={wf.enabled ? 'Pause workflow' : 'Enable workflow'}
                >
                  {wf.enabled ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                </button>
                <button
                  type="button"
                  onClick={() => onDelete(wf.id)}
                  className="rounded-lg border border-slate-700 bg-slate-900 p-1 text-rose-300"
                  title="Delete workflow"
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
