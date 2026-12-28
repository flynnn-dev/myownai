import { useEffect, useState } from 'react'
import {
  Bot,
  CheckCircle2,
  FileText,
  KeyRound,
  RefreshCw,
  RotateCcw,
  Save,
  Shield,
  Sliders,
  Volume2,
  X,
} from 'lucide-react'
import { api } from '../services/api'
import type {
  AuditEntry,
  FlynnPreferences,
  FlynnSettings,
  ProviderMode,
  SettingsResponse,
} from '../types/flynn'

interface SettingsModalProps {
  open: boolean
  data: SettingsResponse | null
  voices: SpeechSynthesisVoice[]
  forceWhisper: boolean
  onSetForceWhisper: (val: boolean) => void
  onClose: () => void
  onSaved: (updated: SettingsResponse) => void
  onTestVoice: (text: string) => void
}

type TabKey = 'ai' | 'voice' | 'memory' | 'audit'

export function SettingsModal({
  open,
  data,
  voices,
  forceWhisper,
  onSetForceWhisper,
  onClose,
  onSaved,
  onTestVoice,
}: SettingsModalProps) {
  const [tab, setTab] = useState<TabKey>('ai')
  const [settings, setSettings] = useState<FlynnSettings | null>(null)
  const [prefs, setPrefs] = useState<FlynnPreferences | null>(null)
  const [cloudModels, setCloudModels] = useState<string[]>([])
  const [localModels, setLocalModels] = useState<string[]>([])
  const [domainsText, setDomainsText] = useState('')
  const [loadingModels, setLoadingModels] = useState(false)
  const [auditEntries, setAuditEntries] = useState<AuditEntry[]>([])
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [savedBanner, setSavedBanner] = useState(false)

  useEffect(() => {
    if (!open || !data) return
    setSettings(data.settings)
    setPrefs(data.preferences)
    setDomainsText((data.settings.browser_allowed_domains ?? []).join(', '))
    setError(null)
    setSavedBanner(false)
  }, [open, data])

  const loadModels = async () => {
    setLoadingModels(true)
    const [cloudRes, localRes] = await Promise.allSettled([
      api.getProviderModels('cloud'),
      api.getProviderModels('local'),
    ])
    if (cloudRes.status === 'fulfilled') setCloudModels(cloudRes.value.models)
    if (localRes.status === 'fulfilled') setLocalModels(localRes.value.models)
    setLoadingModels(false)
  }

  const loadAudit = async () => {
    try {
      const res = await api.getAudit(60)
      setAuditEntries(res.entries)
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    if (!open) return
    void loadModels()
    void loadAudit()
  }, [open])

  if (!open || !settings || !prefs || !data) return null

  const handleSave = async () => {
    setSaving(true)
    setError(null)
    try {
      const domains = domainsText
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean)
      const res = await api.updateSettings({
        settings: { ...settings, browser_allowed_domains: domains },
        preferences: prefs,
      })
      onSaved(res)
      setSavedBanner(true)
      window.setTimeout(() => setSavedBanner(false), 2000)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save settings.')
    } finally {
      setSaving(false)
    }
  }

  const handleReset = async () => {
    setSaving(true)
    setError(null)
    try {
      const res = await api.resetSettings()
      onSaved(res)
      setSettings(res.settings)
      setPrefs(res.preferences)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to reset settings.')
    } finally {
      setSaving(false)
    }
  }

  const tabs: { key: TabKey; label: string; icon: typeof Bot }[] = [
    { key: 'ai', label: 'AI Brain', icon: Bot },
    { key: 'voice', label: 'Voice & Audio', icon: Volume2 },
    { key: 'memory', label: 'Personalization', icon: Sliders },
    { key: 'audit', label: 'Audit Log', icon: FileText },
  ]

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="flynn-panel flex max-h-[88vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="flex items-center justify-between border-b border-cyan-500/20 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <Shield className="h-5 w-5 text-cyan-400" />
            <div>
              <h2 className="text-base font-semibold text-cyan-50">FLYNN Configuration</h2>
              <p className="text-xs text-slate-400">
                Persistent settings saved in SQLite · API keys stay in server environment variables
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Tabs */}
        <div className="flex border-b border-cyan-500/15 bg-slate-950/60 px-4">
          {tabs.map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={`inline-flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-xs font-medium transition ${
                tab === key
                  ? 'border-cyan-400 text-cyan-200'
                  : 'border-transparent text-slate-400 hover:text-slate-200'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>

        {/* Tab Body */}
        <div className="flex-1 space-y-4 overflow-y-auto p-5 text-xs">
          {tab === 'ai' ? (
            <>
              <div className="rounded-xl border border-cyan-500/20 bg-slate-950/65 p-3.5">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 font-medium text-cyan-200">
                    <KeyRound className="h-3.5 w-3.5" />
                    Environment Credentials
                  </span>
                  <button
                    type="button"
                    onClick={() => void loadModels()}
                    disabled={loadingModels}
                    className="inline-flex items-center gap-1 text-[11px] text-cyan-300 hover:underline"
                  >
                    <RefreshCw className={`h-3 w-3 ${loadingModels ? 'animate-spin' : ''}`} />
                    Refresh models
                  </button>
                </div>
                <div className="mt-2 grid gap-1.5 text-[11px] text-slate-300 sm:grid-cols-2">
                  <div>
                    OpenAI Key:{' '}
                    <span
                      className={
                        data.environment.openai_configured ? 'text-emerald-300 font-semibold' : 'text-amber-300'
                      }
                    >
                      {data.environment.openai_configured ? 'Configured (.env)' : 'Not configured'}
                    </span>
                  </div>
                  <div className="truncate font-mono-tech text-slate-400">
                    Ollama: {data.environment.ollama_host}
                  </div>
                </div>
              </div>

              <div>
                <label className="mb-1.5 block font-medium text-slate-200">Provider Mode</label>
                <div className="grid grid-cols-3 gap-2">
                  {(['hybrid', 'cloud', 'local'] as ProviderMode[]).map((m) => (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setSettings({ ...settings, provider_mode: m })}
                      className={`rounded-xl border px-3 py-2 text-left transition ${
                        settings.provider_mode === m
                          ? 'border-cyan-400 bg-cyan-500/15 text-cyan-100'
                          : 'border-slate-800 bg-slate-950/70 text-slate-400 hover:border-slate-700'
                      }`}
                    >
                      <div className="font-semibold capitalize">{m}</div>
                      <div className="mt-0.5 text-[10px] text-slate-400">
                        {m === 'hybrid'
                          ? 'Cloud first, Ollama fallback'
                          : m === 'cloud'
                            ? 'OpenAI only'
                            : 'Local Ollama only'}
                      </div>
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1.5 block font-medium text-slate-200">OpenAI Model</label>
                  <input
                    list="flynn-cloud-models"
                    value={settings.openai_model}
                    onChange={(e) => setSettings({ ...settings, openai_model: e.target.value })}
                    className="w-full rounded-xl border border-cyan-500/25 bg-slate-950 px-3 py-2 font-mono-tech text-slate-100 outline-none focus:border-cyan-400"
                    placeholder="gpt-4o-mini"
                  />
                  <datalist id="flynn-cloud-models">
                    {cloudModels.map((m) => (
                      <option key={m} value={m} />
                    ))}
                  </datalist>
                  <p className="mt-1 text-[10px] text-slate-500">
                    {cloudModels.length
                      ? `${cloudModels.length} OpenAI models discovered`
                      : 'Enter any valid OpenAI chat model ID'}
                  </p>
                </div>

                <div>
                  <label className="mb-1.5 block font-medium text-slate-200">Ollama Local Model</label>
                  <input
                    list="flynn-local-models"
                    value={settings.ollama_model}
                    onChange={(e) => setSettings({ ...settings, ollama_model: e.target.value })}
                    className="w-full rounded-xl border border-cyan-500/25 bg-slate-950 px-3 py-2 font-mono-tech text-slate-100 outline-none focus:border-cyan-400"
                    placeholder="llama3.2"
                  />
                  <datalist id="flynn-local-models">
                    {localModels.map((m) => (
                      <option key={m} value={m} />
                    ))}
                  </datalist>
                  <p className="mt-1 text-[10px] text-slate-500">
                    {localModels.length
                      ? `${localModels.length} local Ollama model(s) installed`
                      : 'Run "ollama pull llama3.2" to install locally'}
                  </p>
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 flex justify-between font-medium text-slate-200">
                    <span>Temperature</span>
                    <span className="font-mono-tech text-cyan-300">{settings.temperature.toFixed(2)}</span>
                  </label>
                  <input
                    type="range"
                    min={0}
                    max={1.5}
                    step={0.05}
                    value={settings.temperature}
                    onChange={(e) => setSettings({ ...settings, temperature: Number(e.target.value) })}
                    className="w-full accent-cyan-400"
                  />
                </div>

                <div>
                  <label className="mb-1 flex justify-between font-medium text-slate-200">
                    <span>Context Window (messages)</span>
                    <span className="font-mono-tech text-cyan-300">{settings.history_context_messages}</span>
                  </label>
                  <input
                    type="range"
                    min={0}
                    max={50}
                    step={2}
                    value={settings.history_context_messages}
                    onChange={(e) =>
                      setSettings({ ...settings, history_context_messages: Number(e.target.value) })
                    }
                    className="w-full accent-cyan-400"
                  />
                </div>
              </div>

              <label className="flex cursor-pointer items-center justify-between rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5">
                <div>
                  <div className="font-medium text-slate-200">Attach Screenshot by Default</div>
                  <div className="text-[11px] text-slate-400">
                    Send current screen image on every chat message (requires a vision-capable model)
                  </div>
                </div>
                <input
                  type="checkbox"
                  checked={settings.attach_screenshot}
                  onChange={(e) => setSettings({ ...settings, attach_screenshot: e.target.checked })}
                  className="h-4 w-4 accent-cyan-400"
                />
              </label>

              <div className="space-y-3 rounded-xl border border-cyan-500/20 bg-slate-950/55 p-3.5">
                <div className="font-semibold text-cyan-200">Autonomous Agent & Browser Controls</div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 flex justify-between font-medium text-slate-200">
                      <span>Max Steps / Task</span>
                      <span className="font-mono-tech text-cyan-300">{settings.agent_max_steps}</span>
                    </label>
                    <input
                      type="range"
                      min={5}
                      max={30}
                      step={1}
                      value={settings.agent_max_steps}
                      onChange={(e) =>
                        setSettings({ ...settings, agent_max_steps: Number(e.target.value) })
                      }
                      className="w-full accent-cyan-400"
                    />
                  </div>
                  <div>
                    <label className="mb-1 flex justify-between font-medium text-slate-200">
                      <span>Max Retries / Step</span>
                      <span className="font-mono-tech text-cyan-300">{settings.agent_max_retries}</span>
                    </label>
                    <input
                      type="range"
                      min={0}
                      max={3}
                      step={1}
                      value={settings.agent_max_retries}
                      onChange={(e) =>
                        setSettings({ ...settings, agent_max_retries: Number(e.target.value) })
                      }
                      className="w-full accent-cyan-400"
                    />
                  </div>
                </div>

                <div>
                  <label className="mb-1 block font-medium text-slate-200">
                    Browser Allowed Domains (comma-separated, empty = allow public https://)
                  </label>
                  <input
                    value={domainsText}
                    onChange={(e) => setDomainsText(e.target.value)}
                    placeholder="example.com, wikipedia.org, github.com"
                    className="w-full rounded-xl border border-cyan-500/25 bg-slate-950 px-3 py-2 font-mono-tech text-slate-100 outline-none focus:border-cyan-400"
                  />
                </div>

                <label className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2">
                  <div>
                    <div className="font-medium text-slate-200">Headless Browser Automation</div>
                    <div className="text-[10px] text-slate-400">
                      Run Playwright Chromium in background without opening a visible browser window
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    checked={settings.browser_headless}
                    onChange={(e) => setSettings({ ...settings, browser_headless: e.target.checked })}
                    className="h-4 w-4 accent-cyan-400"
                  />
                </label>

                <div className="grid gap-3 pt-1 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block font-medium text-slate-200">Web Search Provider</label>
                    <select
                      value={settings.search_provider || 'auto'}
                      onChange={(e) => setSettings({ ...settings, search_provider: e.target.value })}
                      className="w-full rounded-xl border border-cyan-500/25 bg-slate-950 px-3 py-2 text-slate-100 outline-none focus:border-cyan-400"
                    >
                      <option value="auto">Auto (Configured API → Open Public)</option>
                      <option value="tavily">Tavily Search API</option>
                      <option value="brave">Brave Search API</option>
                      <option value="serper">Serper Google API</option>
                      <option value="searxng">SearXNG Instance</option>
                      <option value="open_public">Open Public APIs (Wikipedia + GitHub)</option>
                    </select>
                  </div>
                  <div className="flex flex-col justify-end">
                    <div className="flex flex-wrap gap-1">
                      {(data.environment.search_providers ?? []).map((sp) => (
                        <span
                          key={sp.id}
                          className={`rounded border px-1.5 py-0.5 text-[10px] ${
                            sp.configured
                              ? 'border-emerald-400/35 bg-emerald-500/10 text-emerald-300'
                              : 'border-slate-800 bg-slate-950 text-slate-500'
                          }`}
                        >
                          {sp.id}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </>
          ) : null}

          {tab === 'voice' ? (
            <>
              <label className="flex cursor-pointer items-center justify-between rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5">
                <div>
                  <div className="font-medium text-slate-200">Speak Responses Aloud (TTS)</div>
                  <div className="text-[11px] text-slate-400">Automatically read FLYNN replies</div>
                </div>
                <input
                  type="checkbox"
                  checked={settings.tts_enabled}
                  onChange={(e) => setSettings({ ...settings, tts_enabled: e.target.checked })}
                  className="h-4 w-4 accent-cyan-400"
                />
              </label>

              <label className="flex cursor-pointer items-center justify-between rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5">
                <div>
                  <div className="font-medium text-slate-200">Auto-Send Spoken Commands</div>
                  <div className="text-[11px] text-slate-400">
                    Submit recognized voice transcripts immediately instead of staging in input box
                  </div>
                </div>
                <input
                  type="checkbox"
                  checked={settings.voice_auto_send}
                  onChange={(e) => setSettings({ ...settings, voice_auto_send: e.target.checked })}
                  className="h-4 w-4 accent-cyan-400"
                />
              </label>

              {data.environment.server_transcription ? (
                <label className="flex cursor-pointer items-center justify-between rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5">
                  <div>
                    <div className="font-medium text-slate-200">Use Whisper Server Transcription</div>
                    <div className="text-[11px] text-slate-400">
                      Record audio locally and transcribe via OpenAI Whisper instead of Browser Speech API
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    checked={forceWhisper}
                    onChange={(e) => onSetForceWhisper(e.target.checked)}
                    className="h-4 w-4 accent-cyan-400"
                  />
                </label>
              ) : null}

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1.5 block font-medium text-slate-200">Speech Language</label>
                  <select
                    value={settings.voice_language}
                    onChange={(e) => setSettings({ ...settings, voice_language: e.target.value })}
                    className="w-full rounded-xl border border-cyan-500/25 bg-slate-950 px-3 py-2 text-slate-100 outline-none focus:border-cyan-400"
                  >
                    <option value="en-US">English (US)</option>
                    <option value="en-GB">English (UK)</option>
                    <option value="en-AU">English (AU)</option>
                    <option value="es-ES">Spanish</option>
                    <option value="fr-FR">French</option>
                    <option value="de-DE">German</option>
                    <option value="ja-JP">Japanese</option>
                    <option value="zh-CN">Chinese (Mandarin)</option>
                  </select>
                </div>

                <div>
                  <label className="mb-1.5 block font-medium text-slate-200">System TTS Voice</label>
                  <select
                    value={settings.tts_voice}
                    onChange={(e) => setSettings({ ...settings, tts_voice: e.target.value })}
                    className="w-full rounded-xl border border-cyan-500/25 bg-slate-950 px-3 py-2 text-slate-100 outline-none focus:border-cyan-400"
                  >
                    <option value="">System Default</option>
                    {voices.map((v) => (
                      <option key={`${v.name}-${v.lang}`} value={v.name}>
                        {v.name} ({v.lang})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 flex justify-between font-medium text-slate-200">
                    <span>Speech Rate</span>
                    <span className="font-mono-tech text-cyan-300">{settings.tts_rate.toFixed(1)}x</span>
                  </label>
                  <input
                    type="range"
                    min={0.6}
                    max={1.8}
                    step={0.1}
                    value={settings.tts_rate}
                    onChange={(e) => setSettings({ ...settings, tts_rate: Number(e.target.value) })}
                    className="w-full accent-cyan-400"
                  />
                </div>

                <div>
                  <label className="mb-1 flex justify-between font-medium text-slate-200">
                    <span>Speech Pitch</span>
                    <span className="font-mono-tech text-cyan-300">{settings.tts_pitch.toFixed(1)}</span>
                  </label>
                  <input
                    type="range"
                    min={0.5}
                    max={1.5}
                    step={0.1}
                    value={settings.tts_pitch}
                    onChange={(e) => setSettings({ ...settings, tts_pitch: Number(e.target.value) })}
                    className="w-full accent-cyan-400"
                  />
                </div>
              </div>

              <button
                type="button"
                onClick={() => onTestVoice('FLYNN systems online. Ready for your command.')}
                className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-3 py-2 font-medium text-cyan-200 hover:bg-cyan-500/20"
              >
                <Volume2 className="h-4 w-4" />
                Test Voice Output
              </button>
            </>
          ) : null}

          {tab === 'memory' ? (
            <>
              <div>
                <label className="mb-1.5 block font-medium text-slate-200">Your Name</label>
                <input
                  value={prefs.user_name}
                  onChange={(e) => setPrefs({ ...prefs, user_name: e.target.value })}
                  placeholder="How should FLYNN address you?"
                  className="w-full rounded-xl border border-cyan-500/25 bg-slate-950 px-3 py-2 text-slate-100 outline-none focus:border-cyan-400"
                />
              </div>

              <div>
                <label className="mb-1.5 block font-medium text-slate-200">Default Save Folder</label>
                <select
                  value={prefs.default_save_dir}
                  onChange={(e) =>
                    setPrefs({
                      ...prefs,
                      default_save_dir: e.target.value as FlynnPreferences['default_save_dir'],
                    })
                  }
                  className="w-full rounded-xl border border-cyan-500/25 bg-slate-950 px-3 py-2 text-slate-100 outline-none focus:border-cyan-400"
                >
                  <option value="Desktop">Desktop</option>
                  <option value="Documents">Documents</option>
                  <option value="Downloads">Downloads</option>
                </select>
              </div>

              <div>
                <label className="mb-1.5 block font-medium text-slate-200">Custom Instructions</label>
                <textarea
                  rows={5}
                  value={prefs.custom_instructions}
                  onChange={(e) => setPrefs({ ...prefs, custom_instructions: e.target.value })}
                  placeholder="Example: Keep responses brief, prefer concise voice replies, and always confirm before typing long paragraphs."
                  className="w-full rounded-xl border border-cyan-500/25 bg-slate-950 px-3 py-2 text-slate-100 outline-none focus:border-cyan-400"
                />
              </div>
            </>
          ) : null}

          {tab === 'audit' ? (
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Latest security and action audit records</span>
                <button
                  type="button"
                  onClick={() => void loadAudit()}
                  className="inline-flex items-center gap-1 text-cyan-300 hover:underline"
                >
                  <RefreshCw className="h-3 w-3" />
                  Refresh
                </button>
              </div>
              <div className="max-h-72 space-y-1.5 overflow-y-auto pr-1">
                {auditEntries.map((entry) => (
                  <div
                    key={entry.id}
                    className="rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-2 font-mono-tech text-[11px]"
                  >
                    <div className="flex items-center justify-between text-cyan-300">
                      <span>{entry.event}</span>
                      <span className="text-slate-500">{new Date(entry.ts).toLocaleString()}</span>
                    </div>
                    <p className="mt-0.5 truncate text-slate-400" title={entry.details}>
                      {entry.details}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          ) : null}

          {error ? (
            <p className="rounded-xl border border-rose-500/35 bg-rose-500/10 px-3 py-2 text-rose-200">
              {error}
            </p>
          ) : null}
          {savedBanner ? (
            <p className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/35 bg-emerald-500/10 px-3 py-2 text-emerald-200">
              <CheckCircle2 className="h-4 w-4" />
              Settings saved to persistent storage.
            </p>
          ) : null}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between border-t border-cyan-500/15 bg-slate-950/70 px-5 py-3">
          <button
            type="button"
            disabled={saving}
            onClick={() => void handleReset()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-300 hover:border-amber-400/50 hover:text-amber-200"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset Defaults
          </button>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-slate-700 px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-slate-900"
            >
              Close
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => void handleSave()}
              className="flynn-btn-primary inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold text-white"
            >
              <Save className="h-3.5 w-3.5" />
              {saving ? 'Saving...' : 'Save Settings'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
