import { Cpu, Sparkles, Trash2 } from 'lucide-react'
import type { FlynnSettings, SystemResourcesDetail } from '../types/flynn'

interface IntelligenceSettingsPanelProps {
  settings: FlynnSettings
  resources: SystemResourcesDetail | null
  onUpdateSettings: (patch: Partial<FlynnSettings>) => void
  onCleanup: () => void
  onRefresh: () => void
}

export function IntelligenceSettingsPanel({
  settings,
  resources,
  onUpdateSettings,
  onCleanup,
  onRefresh,
}: IntelligenceSettingsPanelProps) {
  const hw = resources?.hardware
  const caps = resources?.gemini?.capabilities
  const usage = resources?.gemini?.usage

  return (
    <div className="space-y-3.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-cyan-50">Intelligence, Personality & Resources</h3>
          <p className="text-[11px] text-slate-400">
            Configure Gemini personality, context/privacy gates, and inspect actual GPU/CPU/usage telemetry.
          </p>
        </div>
        <div className="flex gap-1.5">
          <button
            type="button"
            onClick={onRefresh}
            className="rounded-lg border border-cyan-500/25 bg-slate-900 px-2.5 py-1 text-[11px] text-cyan-200"
          >
            Refresh
          </button>
          <button
            type="button"
            onClick={onCleanup}
            className="inline-flex items-center gap-1 rounded-lg border border-amber-400/35 bg-amber-500/10 px-2.5 py-1 text-[11px] text-amber-200"
          >
            <Trash2 className="h-3 w-3" />
            Run Cleanup
          </button>
        </div>
      </div>

      {/* Personality & Interaction */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-2 rounded-xl border border-cyan-500/20 bg-slate-950/70 p-3">
          <div className="flex items-center gap-1.5 font-semibold text-slate-200">
            <Sparkles className="h-3.5 w-3.5 text-cyan-400" />
            Personality & Privacy
          </div>

          <label className="block space-y-1">
            <span className="text-[10px] text-slate-400">Personality Mode</span>
            <select
              value={settings.personality_mode || 'normal'}
              onChange={(e) => onUpdateSettings({ personality_mode: e.target.value as FlynnSettings['personality_mode'] })}
              className="w-full rounded-lg border border-cyan-500/20 bg-slate-900 px-2 py-1 text-[11px] text-slate-100"
            >
              <option value="normal">Normal</option>
              <option value="concise">Concise</option>
              <option value="detailed">Detailed</option>
              <option value="developer">Developer</option>
              <option value="professional">Professional</option>
              <option value="voice_conversation">Voice Conversation</option>
            </select>
          </label>

          <label className="block space-y-1">
            <span className="text-[10px] text-slate-400">Interaction Mode</span>
            <select
              value={settings.interaction_mode || 'combined'}
              onChange={(e) => onUpdateSettings({ interaction_mode: e.target.value as FlynnSettings['interaction_mode'] })}
              className="w-full rounded-lg border border-cyan-500/20 bg-slate-900 px-2 py-1 text-[11px] text-slate-100"
            >
              <option value="combined">Combined (Voice + Text)</option>
              <option value="text_only">Text Only</option>
              <option value="voice_only">Voice Only</option>
            </select>
          </label>

          <label className="flex items-center gap-2 text-[11px] text-slate-300">
            <input
              type="checkbox"
              checked={settings.cloud_upload_disclosure_required ?? true}
              onChange={(e) => onUpdateSettings({ cloud_upload_disclosure_required: e.target.checked })}
              className="accent-cyan-400"
            />
            Require cloud disclosure before multimodal/screen sends
          </label>
          <label className="flex items-center gap-2 text-[11px] text-slate-300">
            <input
              type="checkbox"
              checked={settings.context_enabled ?? true}
              onChange={(e) => onUpdateSettings({ context_enabled: e.target.checked })}
              className="accent-cyan-400"
            />
            Enable Context Engine
          </label>
        </div>

        {/* Hardware & Gemini Stats */}
        <div className="space-y-2 rounded-xl border border-cyan-500/20 bg-slate-950/70 p-3 text-[11px]">
          <div className="flex items-center gap-1.5 font-semibold text-slate-200">
            <Cpu className="h-3.5 w-3.5 text-cyan-400" />
            Hardware & Gemini Capabilities
          </div>
          <div className="space-y-1 font-mono-tech text-[10px] text-slate-300">
            <div>CPU: {hw?.cpu_physical_cores ?? '—'}C / {hw?.cpu_logical_cores ?? '—'}T ({hw?.cpu_percent ?? 0}%)</div>
            <div>RAM: {hw?.ram_used_gb ?? '—'} / {hw?.ram_total_gb ?? '—'} GB</div>
            <div>
              GPU: {hw?.gpu ? `${hw.gpu.name} · ${hw.gpu.utilization_percent}% · ${hw.gpu.vram_used_mb}/${hw.gpu.vram_total_mb} MiB · ${hw.gpu.temperature_c}°C` : 'Unavailable'}
            </div>
            <div>Tools: ffmpeg={String(hw?.ffmpeg_available ?? false)} · tesseract={String(hw?.tesseract_available ?? false)}</div>
            <div>Model: {caps?.model || '—'} ({caps?.api_version || 'v1beta'}) · {caps?.transport_mode || '—'}</div>
            <div>
              Usage: {usage?.calls ?? 0} call(s) · {usage?.total_tokens ?? 0} tokens · avg {usage?.avg_latency_ms ?? 0}ms
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
