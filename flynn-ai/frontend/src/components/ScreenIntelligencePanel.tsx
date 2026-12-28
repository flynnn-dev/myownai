import { useState } from 'react'
import { Eye, Monitor, RefreshCw, ShieldOff } from 'lucide-react'
import type { ScreenIntelAnalysis, ScreenIntelCapture, ScreenWindowItem } from '../types/flynn'

interface ScreenIntelligencePanelProps {
  sharingActive: boolean
  windows: ScreenWindowItem[]
  capture: ScreenIntelCapture | null
  analysis: ScreenIntelAnalysis | null
  busy: boolean
  onRefreshWindows: () => void
  onCapture: (mode: 'desktop' | 'window' | 'region', hwnd?: number | null) => void
  onAnalyze: (prompt: string, disclosureAck: boolean, useAi: boolean) => void
  onStopSharing: () => void
}

export function ScreenIntelligencePanel({
  sharingActive,
  windows,
  capture,
  analysis,
  busy,
  onRefreshWindows,
  onCapture,
  onAnalyze,
  onStopSharing,
}: ScreenIntelligencePanelProps) {
  const [selectedHwnd, setSelectedHwnd] = useState<string>('')
  const [prompt, setPrompt] = useState('Explain what is on my screen and highlight any errors or key controls.')
  const [ackCloud, setAckCloud] = useState(false)

  return (
    <div className="space-y-3.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-cyan-50">Screen Intelligence</h3>
          <p className="text-[11px] text-slate-400">
            Capture desktop or selected window on demand. UIA controls are checked before coordinates.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className={`rounded-full px-2.5 py-0.5 text-[10px] font-medium ${sharingActive ? 'bg-amber-500/20 text-amber-200 border border-amber-400/35' : 'bg-slate-800 text-slate-400'}`}>
            {sharingActive ? 'Screen Cached' : 'Sharing Off'}
          </span>
          <button
            type="button"
            onClick={onStopSharing}
            className="inline-flex items-center gap-1 rounded-lg border border-rose-500/35 bg-rose-500/10 px-2.5 py-1 text-[11px] text-rose-200 hover:bg-rose-500/20"
          >
            <ShieldOff className="h-3.5 w-3.5" />
            Stop Sharing
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => onCapture('desktop', null)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/35 bg-cyan-500/15 px-3 py-1.5 font-medium text-cyan-100 hover:bg-cyan-500/25 disabled:opacity-50"
        >
          <Monitor className="h-3.5 w-3.5" />
          Capture Desktop
        </button>

        <select
          value={selectedHwnd}
          onChange={(e) => setSelectedHwnd(e.target.value)}
          className="max-w-[240px] rounded-lg border border-cyan-500/25 bg-slate-900 px-2 py-1.5 text-[11px] text-slate-100"
        >
          <option value="">Select window...</option>
          {windows.filter((w) => !w.is_dashboard).map((w) => (
            <option key={w.hwnd} value={String(w.hwnd)}>
              {w.title} ({w.process || 'app'})
            </option>
          ))}
        </select>

        <button
          type="button"
          disabled={busy || !selectedHwnd}
          onClick={() => onCapture('window', Number(selectedHwnd))}
          className="rounded-lg border border-cyan-500/25 bg-slate-900 px-2.5 py-1.5 text-[11px] text-cyan-100 disabled:opacity-45"
        >
          Capture Window
        </button>

        <button
          type="button"
          onClick={onRefreshWindows}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-[11px] text-slate-300"
        >
          <RefreshCw className="h-3 w-3" />
          Refresh Windows
        </button>
      </div>

      {capture ? (
        <div className="space-y-2 rounded-xl border border-cyan-500/20 bg-slate-950/75 p-3">
          <img
            src={`data:${capture.mime};base64,${capture.image}`}
            alt="Screen intelligence capture"
            className="max-h-64 w-full rounded-lg border border-cyan-500/20 object-contain bg-black"
          />
          <div className="flex flex-wrap items-center gap-2">
            <input
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              className="flex-1 rounded-lg border border-cyan-500/20 bg-slate-900 px-2.5 py-1.5 text-[11px] text-slate-100"
            />
            <label className="flex items-center gap-1 text-[11px] text-slate-300">
              <input type="checkbox" checked={ackCloud} onChange={(e) => setAckCloud(e.target.checked)} className="accent-cyan-400" />
              Approve cloud send
            </label>
            <button
              type="button"
              disabled={busy}
              onClick={() => onAnalyze(prompt, true, ackCloud)}
              className="flynn-btn-primary inline-flex items-center gap-1 rounded-lg px-3 py-1.5 font-medium text-white"
            >
              <Eye className="h-3.5 w-3.5" />
              {ackCloud ? 'Analyze with Gemini' : 'Analyze (Local UIA)'}
            </button>
          </div>
        </div>
      ) : null}

      {analysis ? (
        <div className="space-y-2 rounded-xl border border-cyan-500/20 bg-slate-950/75 p-3 text-[11px]">
          <div className="font-semibold text-cyan-200">{analysis.analysis.summary}</div>
          <div className="text-slate-400">
            Engine: <span className="font-mono-tech text-slate-200">{analysis.analysis.engine}</span> · OCR:{' '}
            <span className="font-mono-tech text-slate-200">{analysis.ocr.engine}</span> · Confidence:{' '}
            <span className="font-mono-tech text-cyan-300">{(analysis.analysis.confidence * 100).toFixed(0)}%</span>
          </div>
          {analysis.analysis.errors_found.length > 0 ? (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-2 text-rose-200">
              Errors detected: {analysis.analysis.errors_found.join(' · ')}
            </div>
          ) : null}
          {analysis.ocr.text ? (
            <pre className="max-h-32 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-2 font-mono-tech text-[10px] text-slate-300">
              {analysis.ocr.text}
            </pre>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}
