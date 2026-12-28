import { useState, type FormEvent } from 'react'
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Camera,
  Download,
  ExternalLink,
  FileText,
  Globe,
  Loader2,
  MousePointerClick,
  Plus,
  Power,
  RefreshCw,
  Shield,
  X,
} from 'lucide-react'
import type {
  BrowserDownloadItem,
  BrowserPageIntelligence,
  BrowserState,
  BrowserTab,
} from '../types/flynn'

interface BrowserControlPanelProps {
  status: BrowserState | null
  tabs: BrowserTab[]
  pageIntel: BrowserPageIntelligence | null
  browserShot: { image: string; mime: string; url: string; title: string; timestamp: string } | null
  downloads: BrowserDownloadItem[]
  busy: boolean
  error: string | null
  onLaunch: (persistent: boolean) => void
  onCloseBrowser: () => void
  onNavigate: (url: string, persistent: boolean) => void
  onInteract: (action: 'back' | 'forward' | 'refresh' | 'scroll' | 'screenshot' | 'click' | 'fill', opts?: { selector?: string; value?: string; direction?: 'up' | 'down'; approved?: boolean }) => void
  onNewTab: (url?: string) => void
  onSwitchTab: (index: number) => void
  onCloseTab: (index: number) => void
  onReadPage: () => void
  onDownload: (url: string, confirmExecutable?: boolean) => void
}

export function BrowserControlPanel({
  status,
  tabs,
  pageIntel,
  browserShot,
  downloads,
  busy,
  error,
  onLaunch,
  onCloseBrowser,
  onNavigate,
  onInteract,
  onNewTab,
  onSwitchTab,
  onCloseTab,
  onReadPage,
  onDownload,
}: BrowserControlPanelProps) {
  const [urlInput, setUrlInput] = useState('')
  const [persistent, setPersistent] = useState(false)
  const [downloadUrl, setDownloadUrl] = useState('')
  const [confirmExecUrl, setConfirmExecUrl] = useState<string | null>(null)
  const [subTab, setSubTab] = useState<'view' | 'intel' | 'downloads'>('view')

  const isOpen = Boolean(status?.open)

  const handleGo = (e: FormEvent) => {
    e.preventDefault()
    const target = urlInput.trim()
    if (!target || busy) return
    onNavigate(target, persistent)
  }

  const handleDownloadSubmit = (e: FormEvent) => {
    e.preventDefault()
    const target = downloadUrl.trim()
    if (!target || busy) return
    if (/\.(exe|msi|bat|cmd|ps1|vbs|scr|jar|dll)(\?|$)/i.test(target)) {
      setConfirmExecUrl(target)
      return
    }
    setDownloadUrl('')
    onDownload(target, false)
  }

  return (
    <section className="flynn-panel flex flex-col gap-3 rounded-2xl p-4">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Globe className="h-4 w-4 text-cyan-400" />
          <h2 className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-200">
            Browser Control
          </h2>
          <span
            className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
              isOpen
                ? 'border-emerald-400/35 bg-emerald-500/10 text-emerald-300'
                : 'border-slate-700 bg-slate-900 text-slate-400'
            }`}
          >
            {isOpen ? `${status?.engine || 'Chromium'} · Open` : 'Idle'}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <label
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-cyan-500/20 bg-slate-950/75 px-2 py-1 text-[10px] text-slate-300"
            title="Keep a local login session profile across restarts (user signs in manually)"
          >
            <input
              type="checkbox"
              checked={persistent}
              onChange={(e) => setPersistent(e.target.checked)}
              className="accent-cyan-400"
            />
            <Shield className="h-3 w-3 text-cyan-400" />
            Persistent Profile
          </label>

          {isOpen ? (
            <button
              type="button"
              disabled={busy}
              onClick={onCloseBrowser}
              className="inline-flex items-center gap-1 rounded-lg border border-rose-500/35 bg-rose-500/10 px-2.5 py-1 text-[11px] font-medium text-rose-200 hover:bg-rose-500/20"
            >
              <Power className="h-3 w-3" />
              Close
            </button>
          ) : (
            <button
              type="button"
              disabled={busy}
              onClick={() => onLaunch(persistent)}
              className="flynn-btn-primary inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-semibold text-white"
            >
              {busy ? <Loader2 className="h-3 w-3 animate-spin" /> : <Globe className="h-3 w-3" />}
              Launch
            </button>
          )}
        </div>
      </div>

      {/* Navigation Bar */}
      <form onSubmit={handleGo} className="flex flex-wrap items-center gap-1.5">
        <button
          type="button"
          disabled={!isOpen || busy}
          onClick={() => onInteract('back')}
          className="rounded-lg border border-slate-700/80 bg-slate-900/80 p-1.5 text-slate-300 hover:border-cyan-400/40 disabled:opacity-40"
          title="Back"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          disabled={!isOpen || busy}
          onClick={() => onInteract('forward')}
          className="rounded-lg border border-slate-700/80 bg-slate-900/80 p-1.5 text-slate-300 hover:border-cyan-400/40 disabled:opacity-40"
          title="Forward"
        >
          <ArrowRight className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          disabled={!isOpen || busy}
          onClick={() => onInteract('refresh')}
          className="rounded-lg border border-slate-700/80 bg-slate-900/80 p-1.5 text-slate-300 hover:border-cyan-400/40 disabled:opacity-40"
          title="Refresh"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${busy ? 'animate-spin' : ''}`} />
        </button>

        <input
          value={urlInput}
          onChange={(e) => setUrlInput(e.target.value)}
          placeholder={status?.url || 'https://laravel.com/docs'}
          className="min-w-[180px] flex-1 rounded-xl border border-cyan-500/25 bg-slate-950/90 px-3 py-1.5 font-mono-tech text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-cyan-400"
        />

        <button
          type="submit"
          disabled={busy || !urlInput.trim()}
          className="flynn-btn-primary rounded-xl px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-45"
        >
          Go
        </button>
        <button
          type="button"
          disabled={!isOpen || busy}
          onClick={onReadPage}
          className="inline-flex items-center gap-1 rounded-xl border border-cyan-500/25 bg-slate-900 px-2.5 py-1.5 text-[11px] text-cyan-200 hover:border-cyan-400/50 disabled:opacity-40"
          title="Extract Page Intelligence"
        >
          <FileText className="h-3.5 w-3.5" />
          Read
        </button>
        <button
          type="button"
          disabled={!isOpen || busy}
          onClick={() => onInteract('screenshot')}
          className="rounded-xl border border-cyan-500/25 bg-slate-900 p-1.5 text-cyan-200 hover:border-cyan-400/50 disabled:opacity-40"
          title="Capture Browser Screenshot"
        >
          <Camera className="h-3.5 w-3.5" />
        </button>
      </form>

      {/* Active Tabs */}
      <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
        {tabs.map((tab) => (
          <div
            key={tab.index}
            className={`flex max-w-[190px] shrink-0 items-center gap-1.5 rounded-lg border px-2 py-1 text-[11px] ${
              tab.active
                ? 'border-cyan-400/50 bg-cyan-500/15 text-cyan-100'
                : 'border-slate-800 bg-slate-950/70 text-slate-400'
            }`}
          >
            <button
              type="button"
              onClick={() => onSwitchTab(tab.index)}
              className="truncate text-left"
              title={tab.url}
            >
              {tab.title || tab.url || `Tab ${tab.index + 1}`}
            </button>
            <button
              type="button"
              onClick={() => onCloseTab(tab.index)}
              className="rounded p-0.5 hover:bg-slate-800 hover:text-rose-300"
              title="Close tab"
            >
              <X className="h-2.5 w-2.5" />
            </button>
          </div>
        ))}
        <button
          type="button"
          disabled={busy}
          onClick={() => onNewTab(urlInput.trim() || undefined)}
          className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-cyan-500/25 bg-slate-900 px-2 py-1 text-[11px] text-cyan-300 hover:border-cyan-400/50"
          title="Open new tab"
        >
          <Plus className="h-3 w-3" />
          Tab
        </button>
      </div>

      {/* Sub-navigation */}
      <div className="flex items-center gap-2 border-b border-cyan-500/15 text-[11px]">
        {[
          { id: 'view' as const, label: 'Viewport' },
          { id: 'intel' as const, label: `Page Intelligence (${pageIntel?.links.length ?? 0} links)` },
          { id: 'downloads' as const, label: `Downloads (${downloads.length})` },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setSubTab(t.id)}
            className={`border-b-2 px-2.5 py-1.5 font-medium transition ${
              subTab === t.id
                ? 'border-cyan-400 text-cyan-200'
                : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {subTab === 'view' ? (
        <div className="space-y-2">
          <div className="overflow-hidden rounded-xl border border-cyan-500/20 bg-slate-950/90">
            {browserShot ? (
              <img
                src={`data:${browserShot.mime};base64,${browserShot.image}`}
                alt={browserShot.title || 'Browser viewport'}
                className="block aspect-video w-full object-contain bg-black"
              />
            ) : (
              <div className="flex aspect-video flex-col items-center justify-center gap-2 p-6 text-center text-xs text-slate-500">
                <Globe className="h-7 w-7 text-cyan-500/35" />
                <span>
                  {isOpen
                    ? `Active page: ${status?.url || 'blank'}`
                    : 'Enter a URL above or launch the Playwright browser session.'}
                </span>
              </div>
            )}
          </div>
          {isOpen ? (
            <div className="flex items-center justify-between text-[11px] text-slate-400">
              <span className="truncate font-mono-tech">{status?.url}</span>
              <div className="flex gap-1.5">
                <button
                  type="button"
                  onClick={() => onInteract('scroll', { direction: 'up' })}
                  className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[10px] hover:text-cyan-200"
                >
                  Scroll Up
                </button>
                <button
                  type="button"
                  onClick={() => onInteract('scroll', { direction: 'down' })}
                  className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[10px] hover:text-cyan-200"
                >
                  Scroll Down
                </button>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      {subTab === 'intel' ? (
        <div className="max-h-72 space-y-2.5 overflow-y-auto pr-1 text-[11px]">
          {!pageIntel ? (
            <div className="py-6 text-center text-slate-500">
              Click <strong>Read</strong> to extract headings, text, tables, links, and semantic DOM controls.
            </div>
          ) : (
            <>
              {pageIntel.challenge ? (
                <div className="flex items-start gap-2 rounded-lg border border-amber-400/45 bg-amber-500/15 p-2.5 text-amber-200">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{pageIntel.challenge.message}</span>
                </div>
              ) : null}
              <div className="rounded-lg border border-slate-800 bg-slate-950/75 p-2.5">
                <div className="font-semibold text-cyan-100">{pageIntel.title || pageIntel.url}</div>
                <div className="mt-0.5 text-[10px] text-slate-400">
                  Author: {pageIntel.author || 'Not provided'} · Published:{' '}
                  {pageIntel.published_at || 'Not provided'} · Tables: {pageIntel.tables.length}
                </div>
              </div>
              {pageIntel.headings.length > 0 ? (
                <div>
                  <p className="mb-1 font-medium text-slate-300">Headings</p>
                  <div className="flex flex-wrap gap-1">
                    {pageIntel.headings.slice(0, 12).map((h, i) => (
                      <span
                        key={i}
                        className="rounded border border-cyan-500/20 bg-slate-900 px-1.5 py-0.5 text-[10px] text-cyan-200"
                      >
                        {h.level}: {h.text}
                      </span>
                    ))}
                  </div>
                </div>
              ) : null}
              {pageIntel.elements.length > 0 ? (
                <div>
                  <p className="mb-1 font-medium text-slate-300">Interactive Elements (click to interact)</p>
                  <div className="flex flex-wrap gap-1">
                    {pageIntel.elements.slice(0, 16).map((el, i) => (
                      <button
                        key={i}
                        type="button"
                        onClick={() => onInteract('click', { selector: el.selector })}
                        className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[10px] text-slate-200 hover:border-cyan-400/50 hover:text-cyan-200"
                        title={`Role: ${el.role} | Selector: ${el.selector}`}
                      >
                        <MousePointerClick className="h-2.5 w-2.5 text-cyan-400" />
                        {el.label || el.selector}
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}
              {pageIntel.links.length > 0 ? (
                <div>
                  <p className="mb-1 font-medium text-slate-300">Extracted Links</p>
                  <div className="space-y-1">
                    {pageIntel.links.slice(0, 10).map((lnk, i) => (
                      <div key={i} className="flex items-center justify-between gap-2 rounded bg-slate-950/60 px-2 py-1">
                        <a
                          href={lnk.href}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 truncate text-cyan-300 hover:underline"
                        >
                          <ExternalLink className="h-2.5 w-2.5 shrink-0" />
                          {lnk.text}
                        </a>
                        <span className="shrink-0 font-mono-tech text-[9px] text-slate-500">{lnk.domain}</span>
                      </div>
                    ))}
                  </div>
                </div>
              ) : null}
            </>
          )}
        </div>
      ) : null}

      {subTab === 'downloads' ? (
        <div className="space-y-2.5 text-xs">
          <form onSubmit={handleDownloadSubmit} className="flex gap-1.5">
            <input
              value={downloadUrl}
              onChange={(e) => setDownloadUrl(e.target.value)}
              placeholder="Paste permitted document URL to download..."
              className="flex-1 rounded-xl border border-cyan-500/25 bg-slate-950 px-3 py-1.5 font-mono-tech text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-cyan-400"
            />
            <button
              type="submit"
              disabled={busy || !downloadUrl.trim()}
              className="inline-flex items-center gap-1 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-medium text-cyan-100 hover:bg-cyan-500/25 disabled:opacity-45"
            >
              <Download className="h-3.5 w-3.5" />
              Save
            </button>
          </form>

          {confirmExecUrl ? (
            <div className="space-y-2 rounded-xl border border-rose-500/45 bg-rose-950/35 p-3 text-[11px] text-rose-100">
              <div className="flex items-center gap-1.5 font-semibold text-rose-200">
                <AlertTriangle className="h-4 w-4 text-rose-400" />
                Executable Download Confirmation
              </div>
              <p className="break-all text-rose-200/90">
                {confirmExecUrl} appears to be an executable. FLYNN will never auto-run it. Confirm download?
              </p>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => {
                    const u = confirmExecUrl
                    setConfirmExecUrl(null)
                    setDownloadUrl('')
                    onDownload(u, true)
                  }}
                  className="rounded-lg bg-rose-600 px-3 py-1 font-semibold text-white hover:bg-rose-500"
                >
                  Confirm Download
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmExecUrl(null)}
                  className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1 text-slate-300"
                >
                  Cancel
                </button>
              </div>
            </div>
          ) : null}

          <div className="max-h-52 space-y-1.5 overflow-y-auto pr-1">
            {downloads.length === 0 ? (
              <p className="py-4 text-center text-[11px] text-slate-500">No downloads recorded yet.</p>
            ) : (
              downloads.map((d) => (
                <div
                  key={d.id}
                  className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/70 px-2.5 py-2 text-[11px]"
                >
                  <div className="min-w-0">
                    <div className="truncate font-medium text-slate-100">{d.filename}</div>
                    <div className="truncate font-mono-tech text-[10px] text-slate-400" title={d.file_path}>
                      {d.content_type || 'file'} · {(d.size_bytes / 1024).toFixed(1)} KB · {d.status}
                    </div>
                  </div>
                  <span className="shrink-0 rounded bg-slate-900 px-1.5 py-0.5 font-mono-tech text-[10px] text-cyan-300">
                    #{d.id}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      ) : null}

      {error ? (
        <p className="rounded-lg border border-rose-500/35 bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-200">
          {error}
        </p>
      ) : null}
    </section>
  )
}
