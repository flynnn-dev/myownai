import { useEffect, useState } from 'react'
import { Mic, MicOff, Square, Volume2, VolumeX } from 'lucide-react'
import type { MicStatus, VoiceEngine } from '../hooks/useVoice'
import type { VoiceCapabilities, VoiceSessionItem, VoiceSettingsData } from '../types/flynn'

interface VoiceControlPanelProps {
  capabilities: VoiceCapabilities | null
  session: VoiceSessionItem | null
  voiceSettings: VoiceSettingsData | null
  micStatus: MicStatus
  voiceEngine: VoiceEngine
  speaking: boolean
  recognizedText: string
  inputDevices: MediaDeviceInfo[]
  outputDevices: MediaDeviceInfo[]
  onStartSession: (micPermission: boolean, mode: 'push_to_talk' | 'hands_free', wakeEnabled: boolean) => void
  onStopSession: () => void
  onToggleMic: () => void
  onInterrupt: () => void
  onUpdateSettings: (patch: Partial<VoiceSettingsData>) => void
  onTestSpeak: (text: string) => void
}

export function VoiceControlPanel({
  capabilities,
  session,
  voiceSettings,
  micStatus,
  voiceEngine,
  speaking,
  recognizedText,
  inputDevices,
  outputDevices,
  onStartSession,
  onStopSession,
  onToggleMic,
  onInterrupt,
  onUpdateSettings,
  onTestSpeak,
}: VoiceControlPanelProps) {
  const [micGranted, setMicGranted] = useState(true)
  const [testText, setTestText] = useState('Hello, FLYNN voice subsystem is online.')
  const [mode, setMode] = useState<'push_to_talk' | 'hands_free'>(voiceSettings?.voice_mode || 'push_to_talk')
  const [wakeEnabled, setWakeEnabled] = useState(voiceSettings?.wake_word_enabled || false)

  useEffect(() => {
    if (voiceSettings) {
      setMode(voiceSettings.voice_mode)
      setWakeEnabled(voiceSettings.wake_word_enabled)
    }
  }, [voiceSettings])

  return (
    <div className="space-y-3.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-cyan-50">Voice Control Center</h3>
          <p className="text-[11px] text-slate-400">
            {capabilities?.honest_note || 'Explicit microphone control with immediate interruption.'}
          </p>
        </div>
        <span className="rounded-full border border-cyan-400/30 bg-cyan-500/10 px-2.5 py-1 font-mono-tech text-[10px] text-cyan-200">
          {capabilities?.gemini_transport_mode || 'turn_based_streaming'} · STT: {capabilities?.stt_engine || voiceEngine}
        </span>
      </div>

      {/* Session & Mic Controls */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-2.5 rounded-xl border border-cyan-500/20 bg-slate-950/70 p-3">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-slate-200">Microphone & Session</span>
            <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${session?.status === 'active' ? 'bg-emerald-500/20 text-emerald-300' : 'bg-slate-800 text-slate-400'}`}>
              {session?.status === 'active' ? 'Active' : 'Idle'}
            </span>
          </div>

          <label className="flex items-center gap-2 text-[11px] text-slate-300">
            <input
              type="checkbox"
              checked={micGranted}
              onChange={(e) => setMicGranted(e.target.checked)}
              className="accent-cyan-400"
            />
            Explicitly permit microphone access (no secret recording)
          </label>

          <div className="flex flex-wrap gap-2">
            <select
              value={mode}
              onChange={(e) => {
                const m = e.target.value as 'push_to_talk' | 'hands_free'
                setMode(m)
                onUpdateSettings({ voice_mode: m })
              }}
              className="rounded-lg border border-cyan-500/25 bg-slate-900 px-2 py-1.5 text-[11px] text-slate-100"
            >
              <option value="push_to_talk">Push-to-Talk</option>
              <option value="hands_free">Hands-Free</option>
            </select>

            <label className="flex items-center gap-1.5 rounded-lg border border-cyan-500/20 bg-slate-900 px-2 py-1.5 text-[11px] text-slate-300">
              <input
                type="checkbox"
                checked={wakeEnabled}
                onChange={(e) => {
                  setWakeEnabled(e.target.checked)
                  onUpdateSettings({ wake_word_enabled: e.target.checked })
                }}
                className="accent-cyan-400"
              />
              Wake Word
            </label>
          </div>

          <div className="flex flex-wrap gap-2">
            {session?.status === 'active' ? (
              <button
                type="button"
                onClick={onStopSession}
                className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 font-medium text-rose-200 hover:bg-rose-500/25"
              >
                <Square className="h-3.5 w-3.5" />
                Stop Session
              </button>
            ) : (
              <button
                type="button"
                onClick={() => onStartSession(micGranted, mode, wakeEnabled)}
                className="flynn-btn-primary inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium text-white"
              >
                <Mic className="h-3.5 w-3.5" />
                Start Session
              </button>
            )}

            <button
              type="button"
              onClick={onToggleMic}
              className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/35 bg-cyan-500/15 px-3 py-1.5 font-medium text-cyan-100 hover:bg-cyan-500/25"
            >
              {micStatus === 'listening' || micStatus === 'recording' ? (
                <>
                  <MicOff className="h-3.5 w-3.5 text-rose-300" />
                  Stop Mic ({micStatus})
                </>
              ) : (
                <>
                  <Mic className="h-3.5 w-3.5" />
                  Talk Now ({micStatus})
                </>
              )}
            </button>

            <button
              type="button"
              onClick={onInterrupt}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 font-medium ${
                speaking
                  ? 'border-amber-400/50 bg-amber-500/20 text-amber-200'
                  : 'border-slate-700 bg-slate-900 text-slate-300 hover:border-cyan-500/40'
              }`}
            >
              <VolumeX className="h-3.5 w-3.5" />
              Interrupt
            </button>
          </div>

          {recognizedText ? (
            <p className="rounded-lg border border-cyan-500/15 bg-slate-900/80 px-2.5 py-1.5 text-[11px] italic text-cyan-100">
              Last transcript: “{recognizedText}”
            </p>
          ) : null}
        </div>

        {/* Device & TTS Settings */}
        <div className="space-y-2.5 rounded-xl border border-cyan-500/20 bg-slate-950/70 p-3">
          <div className="font-semibold text-slate-200">Audio Devices & Synthesis</div>

          <div className="grid grid-cols-1 gap-2">
            <label className="space-y-1">
              <span className="text-[10px] text-slate-400">Input Device (Microphone)</span>
              <select
                value={voiceSettings?.voice_input_device || ''}
                onChange={(e) => onUpdateSettings({ voice_input_device: e.target.value })}
                className="w-full rounded-lg border border-cyan-500/20 bg-slate-900 px-2 py-1 text-[11px] text-slate-100"
              >
                <option value="">System Default</option>
                {inputDevices.map((d) => (
                  <option key={d.deviceId} value={d.deviceId}>
                    {d.label || `Mic ${d.deviceId.slice(0, 8)}`}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1">
              <span className="text-[10px] text-slate-400">Output Device (Speaker)</span>
              <select
                value={voiceSettings?.voice_output_device || ''}
                onChange={(e) => onUpdateSettings({ voice_output_device: e.target.value })}
                className="w-full rounded-lg border border-cyan-500/20 bg-slate-900 px-2 py-1 text-[11px] text-slate-100"
              >
                <option value="">System Default</option>
                {outputDevices.map((d) => (
                  <option key={d.deviceId} value={d.deviceId}>
                    {d.label || `Speaker ${d.deviceId.slice(0, 8)}`}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <label className="space-y-1">
              <span className="text-[10px] text-slate-400">TTS Engine</span>
              <select
                value={voiceSettings?.tts_engine || 'browser'}
                onChange={(e) =>
                  onUpdateSettings({ tts_engine: e.target.value as 'browser' | 'windows_sapi' | 'gemini_tts' })
                }
                className="w-full rounded-lg border border-cyan-500/20 bg-slate-900 px-2 py-1 text-[11px] text-slate-100"
              >
                {(capabilities?.tts_engines || ['browser', 'windows_sapi']).map((eng) => (
                  <option key={eng} value={eng}>{eng}</option>
                ))}
              </select>
            </label>

            <label className="space-y-1">
              <span className="text-[10px] text-slate-400">
                Speed ({(voiceSettings?.tts_rate ?? 1.0).toFixed(2)}x)
              </span>
              <input
                type="range"
                min="0.5"
                max="2"
                step="0.05"
                value={voiceSettings?.tts_rate ?? 1.0}
                onChange={(e) => onUpdateSettings({ tts_rate: parseFloat(e.target.value) })}
                className="w-full accent-cyan-400"
              />
            </label>
          </div>

          <div className="flex gap-2">
            <input
              value={testText}
              onChange={(e) => setTestText(e.target.value)}
              className="flex-1 rounded-lg border border-cyan-500/20 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-100"
              placeholder="Text to synthesize..."
            />
            <button
              type="button"
              onClick={() => onTestSpeak(testText)}
              className="inline-flex items-center gap-1 rounded-lg border border-cyan-400/35 bg-cyan-500/15 px-2.5 py-1 font-medium text-cyan-100 hover:bg-cyan-500/25"
            >
              <Volume2 className="h-3.5 w-3.5" />
              Test TTS
            </button>
          </div>
        </div>
      </div>

      {/* Wake word & Privacy strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-2 text-[11px] text-slate-400">
        <div className="flex items-center gap-2">
          <span>Wake phrase:</span>
          <input
            value={voiceSettings?.wake_word || 'hey flynn'}
            onChange={(e) => onUpdateSettings({ wake_word: e.target.value })}
            className="w-32 rounded border border-cyan-500/20 bg-slate-900 px-2 py-0.5 text-[11px] text-cyan-100"
          />
          <label className="ml-2 flex items-center gap-1">
            <input
              type="checkbox"
              checked={voiceSettings?.noise_suppression ?? true}
              onChange={(e) => onUpdateSettings({ noise_suppression: e.target.checked })}
              className="accent-cyan-400"
            />
            Noise suppression
          </label>
        </div>
        <span>Privacy: raw audio is never retained on disk by default.</span>
      </div>
    </div>
  )
}
