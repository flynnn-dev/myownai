import { Activity } from 'lucide-react'
import type { AutomationLogItem } from '../types/flynn'

interface ActivityLogPanelProps {
  logs: AutomationLogItem[]
}

export function ActivityLogPanel({ logs }: ActivityLogPanelProps) {
  return (
    <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/75 p-3">
      <div className="flex items-center gap-2">
        <Activity className="h-4 w-4 text-cyan-400" />
        <span className="text-xs font-semibold uppercase tracking-[0.15em] text-cyan-200">
          Automation Activity Log
        </span>
      </div>

      {logs.length === 0 ? (
        <p className="py-5 text-center text-xs text-slate-500">No automation activity recorded yet.</p>
      ) : (
        <div className="max-h-72 overflow-auto">
          <table className="w-full text-left text-[10px]">
            <thead className="border-b border-slate-800 text-slate-500">
              <tr>
                <th className="py-1 pr-2">Task</th>
                <th className="py-1 pr-2">Action</th>
                <th className="py-1 pr-2">Status</th>
                <th className="py-1 pr-2">Approval</th>
                <th className="py-1 pr-2">Message</th>
                <th className="py-1">Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono-tech">
              {logs.map((lg) => (
                <tr key={lg.id} className="text-slate-300">
                  <td className="py-1 pr-2 text-slate-500">#{lg.task_id ?? '—'}</td>
                  <td className="py-1 pr-2 text-cyan-300">{lg.action}</td>
                  <td
                    className={`py-1 pr-2 ${
                      lg.level === 'error' ? 'text-rose-300' : lg.level === 'warn' ? 'text-amber-300' : 'text-emerald-300'
                    }`}
                  >
                    {lg.status}
                  </td>
                  <td className="py-1 pr-2 text-slate-400">{lg.approval_status}</td>
                  <td className="max-w-xs truncate py-1 pr-2 font-sans text-[11px]">{lg.message}</td>
                  <td className="py-1 whitespace-nowrap text-slate-500">
                    {new Date(lg.created_at).toLocaleTimeString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
