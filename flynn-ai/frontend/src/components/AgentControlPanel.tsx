import { useState } from 'react'
import { Bot, CheckCircle2, Play, ShieldCheck, XCircle } from 'lucide-react'
import type { AgentDelegationItem, AgentExecutionItem, SpecializedAgent } from '../types/flynn'

interface AgentControlPanelProps {
  agents: SpecializedAgent[]
  executions: AgentExecutionItem[]
  delegations: AgentDelegationItem[]
  busy: boolean
  onToggleAgent: (agentId: string, enabled: boolean) => void
  onExecute: (goal: string, agentId: string | null) => void
  onApprove: (execId: number) => void
  onCancel: (execId: number) => void
}

export function AgentControlPanel({
  agents,
  executions,
  delegations,
  busy,
  onToggleAgent,
  onExecute,
  onApprove,
  onCancel,
}: AgentControlPanelProps) {
  const [goal, setGoal] = useState('')
  const [selectedAgent, setSelectedAgent] = useState('')

  return (
    <div className="space-y-3.5 text-xs">
      <div>
        <h3 className="text-sm font-semibold text-cyan-50">Agent Control Center</h3>
        <p className="text-[11px] text-slate-400">
          8 specialized agents with bounded delegation depth, tool allowlists, approval hashes, and objective verification.
        </p>
      </div>

      {/* Execute Goal */}
      <div className="flex flex-wrap gap-2">
        <select
          value={selectedAgent}
          onChange={(e) => setSelectedAgent(e.target.value)}
          className="rounded-lg border border-cyan-500/25 bg-slate-900 px-2 py-1.5 text-[11px] text-slate-100"
        >
          <option value="">Auto-route</option>
          {agents.map((a) => (
            <option key={a.agent_id} value={a.agent_id}>{a.name}</option>
          ))}
        </select>
        <input
          value={goal}
          onChange={(e) => setGoal(e.target.value)}
          placeholder="Assign a goal to FLYNN's multi-agent coordinator..."
          className="flex-1 rounded-lg border border-cyan-500/25 bg-slate-900 px-3 py-1.5 text-[11px] text-slate-100"
        />
        <button
          type="button"
          disabled={busy || !goal.trim()}
          onClick={() => {
            onExecute(goal.trim(), selectedAgent || null)
            setGoal('')
          }}
          className="flynn-btn-primary inline-flex items-center gap-1 rounded-lg px-3 py-1.5 font-medium text-white disabled:opacity-45"
        >
          <Play className="h-3.5 w-3.5" />
          Execute
        </button>
      </div>

      {/* Agent Registry Grid */}
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {agents.map((a) => (
          <div key={a.agent_id} className="rounded-xl border border-cyan-500/15 bg-slate-950/65 p-2.5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 min-w-0">
                <Bot className="h-3.5 w-3.5 shrink-0 text-cyan-400" />
                <span className="truncate font-semibold text-slate-100">{a.name}</span>
              </div>
              <button
                type="button"
                onClick={() => onToggleAgent(a.agent_id, !a.enabled)}
                className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${a.enabled ? 'bg-emerald-500/20 text-emerald-300' : 'bg-slate-800 text-slate-400'}`}
              >
                {a.enabled ? 'Enabled' : 'Disabled'}
              </button>
            </div>
            <p className="mt-1 text-[10px] text-slate-400">{a.description}</p>
            <div className="mt-1.5 text-[10px] font-mono-tech text-cyan-300/80">
              Tools: {a.allowed_tools.length} · Depth≤{a.max_depth} · Budget≤{a.max_tool_calls}
            </div>
          </div>
        ))}
      </div>

      {/* Recent Executions */}
      <div className="space-y-1.5">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          Executions ({executions.length}) · Delegations ({delegations.length})
        </div>
        {executions.length === 0 ? (
          <p className="text-[11px] text-slate-500">No multi-agent executions yet.</p>
        ) : (
          executions.slice(0, 8).map((ex) => (
            <div key={ex.id} className="rounded-xl border border-cyan-500/15 bg-slate-950/70 p-2.5 text-[11px]">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-cyan-100">
                  #{ex.id} · {ex.agent_id} — {ex.status}
                </span>
                <div className="flex items-center gap-1.5">
                  {ex.status === 'AWAITING_APPROVAL' ? (
                    <button
                      type="button"
                      onClick={() => onApprove(ex.id)}
                      className="inline-flex items-center gap-1 rounded bg-emerald-500/20 px-2 py-0.5 text-emerald-200"
                    >
                      <ShieldCheck className="h-3 w-3" />
                      Approve
                    </button>
                  ) : null}
                  {['PENDING', 'RUNNING', 'AWAITING_APPROVAL'].includes(ex.status) ? (
                    <button
                      type="button"
                      onClick={() => onCancel(ex.id)}
                      className="inline-flex items-center gap-1 rounded bg-rose-500/20 px-2 py-0.5 text-rose-200"
                    >
                      <XCircle className="h-3 w-3" />
                      Cancel
                    </button>
                  ) : null}
                </div>
              </div>
              <div className="mt-1 text-slate-300">{ex.goal}</div>
              {ex.result_summary ? (
                <pre className="mt-1.5 whitespace-pre-wrap rounded bg-slate-900/80 p-2 font-mono-tech text-[10px] text-slate-300">
                  {ex.result_summary}
                </pre>
              ) : null}
              {ex.evaluation ? (
                <div className="mt-1 inline-flex items-center gap-1.5 text-[10px] text-cyan-300">
                  <CheckCircle2 className="h-3 w-3" />
                  Verified evidence={String(ex.evaluation.has_evidence)} · confidence={(ex.evaluation.confidence * 100).toFixed(0)}%
                </div>
              ) : null}
            </div>
          ))
        )}
      </div>
    </div>
  )
}
