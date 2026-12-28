import { useState, type MouseEvent } from 'react'
import {
  Camera,
  Crosshair,
  Eye,
  Layers,
  Loader2,
  Maximize2,
  Monitor,
  RefreshCw,
  ScanSearch,
  X,
} from 'lucide-react'
import type { ScreenshotData, VisionAnalyzeResponse, VisionElement } from '../types/flynn'

interface DesktopMonitorProps {
  screenshot: ScreenshotData | null
  screenResolution: { width: number; height: number } | null
  visionData: VisionAnalyzeResponse | null
  visionElements: VisionElement[]
  loading: boolean
  analyzing: boolean
  error: string | null
  autoRefreshSeconds: number
  onRefresh: () => void
  onAnalyze: () => void
  onChangeAutoRefresh: (seconds: number) => void
  onCopyCoords?: (x: number, y: number) => void
}

function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString()
  } catch {
    return iso
  }
}

export function DesktopMonitor({
  screenshot,
  screenResolution,
  visionData,
  visionElements,
  loading,
  analyzing,
  error,
  autoRefreshSeconds,
  onRefresh,
  onAnalyze,
  onChangeAutoRefresh,
  onCopyCoords,
}: DesktopMonitorProps) {
  const [zoomed, setZoomed] = useState(false)
  const [showOverlay, setShowOverlay] = useState(true)
  const [hoverPoint, setHoverPoint] = useState<{ x: number; y: number } | null>(null)
  const [copiedPoint, setCopiedPoint] = useState<{ x: number; y: number } | null>(null)

  const displayShot = visionData?.screenshot ?? screenshot
  const resWidth = displayShot?.width ?? screenResolution?.width ?? null
  const resHeight = displayShot?.height ?? screenResolution?.height ?? null
  const elements = visionData?.elements?.length ? visionData.elements : visionElements

  const computeCoords = (e: MouseEvent<HTMLImageElement>): { x: number; y: number } | null => {
    if (!displayShot) return null
    const rect = e.currentTarget.getBoundingClientRect()
    if (!rect.width || !rect.height) return null
    const relX = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width))
    const relY = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height))
    return {
      x: Math.round(relX * (displayShot.width - 1)),
      y: Math.round(relY * (displayShot.height - 1)),
    }
  }

  const handleMouseMove = (e: MouseEvent<HTMLImageElement>) => {
    setHoverPoint(computeCoords(e))
  }

  const handleImageClick = (e: MouseEvent<HTMLImageElement>) => {
    const pt = computeCoords(e)
    if (!pt) return
    setCopiedPoint(pt)
    onCopyCoords?.(pt.x, pt.y)
    window.setTimeout(() => setCopiedPoint(null), 1800)
  }

  return (
    <>
      <section className="flynn-panel flex flex-col gap-3 rounded-2xl p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Monitor className="h-4 w-4 text-cyan-400" />
            <h2 className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-200">
              Desktop Vision
            </h2>
            {resWidth && resHeight ? (
              <span className="rounded-md border border-cyan-500/20 bg-slate-900/80 px-1.5 py-0.5 text-[10px] font-mono-tech text-cyan-300">
                {resWidth}×{resHeight}
              </span>
            ) : null}
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <select
              value={autoRefreshSeconds}
              onChange={(e) => onChangeAutoRefresh(Number(e.target.value))}
              aria-label="Screenshot auto refresh"
              className="rounded-lg border border-cyan-500/20 bg-slate-950/90 px-2 py-1 text-[11px] text-slate-300 outline-none focus:border-cyan-400/60"
            >
              <option value={0}>Manual</option>
              <option value={5}>Auto 5s</option>
              <option value={15}>Auto 15s</option>
              <option value={30}>Auto 30s</option>
            </select>

            <button
              type="button"
              onClick={() => setShowOverlay((v) => !v)}
              title="Toggle UI Automation element overlay boxes"
              className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] transition ${
                showOverlay
                  ? 'border-cyan-400/50 bg-cyan-500/15 text-cyan-200'
                  : 'border-slate-700 bg-slate-900 text-slate-400'
              }`}
            >
              <Layers className="h-3 w-3" />
              UI ({elements.length})
            </button>

            <button
              type="button"
              onClick={onAnalyze}
              disabled={analyzing}
              className="inline-flex items-center gap-1 rounded-lg border border-blue-400/35 bg-blue-500/15 px-2.5 py-1 text-[11px] font-medium text-blue-200 transition hover:bg-blue-500/25 disabled:opacity-50"
              title="Capture and analyze desktop interface elements"
            >
              {analyzing ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : (
                <ScanSearch className="h-3 w-3" />
              )}
              Analyze
            </button>

            <button
              type="button"
              onClick={onRefresh}
              disabled={loading}
              className="inline-flex items-center gap-1 rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 text-[11px] font-medium text-cyan-200 transition hover:bg-cyan-500/20 disabled:opacity-50"
            >
              <RefreshCw className={`h-3 w-3 ${loading ? 'animate-spin' : ''}`} />
              Capture
            </button>

            {displayShot ? (
              <button
                type="button"
                onClick={() => setZoomed(true)}
                className="rounded-lg border border-slate-700/80 bg-slate-900/80 p-1 text-slate-300 transition hover:border-cyan-400/40 hover:text-cyan-200"
                title="Expand desktop view"
              >
                <Maximize2 className="h-3.5 w-3.5" />
              </button>
            ) : null}
          </div>
        </div>

        {/* Preview + UIA SVG Overlay */}
        <div className="relative overflow-hidden rounded-xl border border-cyan-500/20 bg-slate-950/90">
          {displayShot ? (
            <div className="relative">
              <img
                src={`data:${displayShot.mime};base64,${displayShot.image}`}
                alt="Live Windows Desktop"
                onMouseMove={handleMouseMove}
                onMouseLeave={() => setHoverPoint(null)}
                onClick={handleImageClick}
                className="block aspect-video w-full cursor-crosshair object-contain bg-black"
                title="Hover for coordinates · Click to insert (x, y) into chat"
              />
              {showOverlay && elements.length > 0 && displayShot.width > 0 && displayShot.height > 0 ? (
                <svg
                  viewBox={`0 0 ${displayShot.width} ${displayShot.height}`}
                  className="pointer-events-none absolute inset-0 h-full w-full"
                  preserveAspectRatio="xMidYMid meet"
                >
                  {elements.slice(0, 25).map((el, i) => (
                    <rect
                      key={`${el.name}-${i}`}
                      x={el.rect.left}
                      y={el.rect.top}
                      width={el.rect.width}
                      height={el.rect.height}
                      fill="rgba(34, 211, 238, 0.05)"
                      stroke={el.category === 'error_message' ? '#f43f5e' : '#22d3ee'}
                      strokeWidth={Math.max(2, displayShot.width / 450)}
                    />
                  ))}
                </svg>
              ) : null}

              {hoverPoint ? (
                <div className="pointer-events-none absolute left-2 top-2 inline-flex items-center gap-1.5 rounded-md border border-cyan-400/40 bg-slate-950/85 px-2 py-0.5 text-[10px] font-mono-tech text-cyan-200 backdrop-blur">
                  <Crosshair className="h-3 w-3 text-cyan-400" />
                  ({hoverPoint.x}, {hoverPoint.y})
                </div>
              ) : null}
              {copiedPoint ? (
                <div className="pointer-events-none absolute right-2 top-2 rounded-md border border-emerald-400/50 bg-emerald-950/90 px-2 py-0.5 text-[10px] font-medium text-emerald-200">
                  Copied ({copiedPoint.x}, {copiedPoint.y}) to input
                </div>
              ) : null}
            </div>
          ) : (
            <div className="flex aspect-video flex-col items-center justify-center gap-2 p-6 text-center text-slate-500">
              <Camera className="h-8 w-8 text-cyan-500/40" />
              <p className="text-xs">No screenshot captured yet</p>
              <button
                type="button"
                onClick={onRefresh}
                className="rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3 py-1 text-xs text-cyan-200 hover:bg-cyan-500/20"
              >
                Capture Desktop
              </button>
            </div>
          )}
        </div>

        {/* Visual Analysis Summary */}
        {visionData ? (
          <div className="space-y-1.5 rounded-xl border border-cyan-500/20 bg-slate-950/75 p-2.5 text-[11px]">
            <div className="flex items-center justify-between gap-2 text-cyan-200">
              <span className="inline-flex items-center gap-1.5 font-semibold">
                <Eye className="h-3.5 w-3.5 text-cyan-400" />
                {visionData.analysis.active_application}
              </span>
              {visionData.observation_id ? (
                <span className="font-mono-tech text-[10px] text-slate-400">
                  Obs #{visionData.observation_id}
                </span>
              ) : null}
            </div>
            <p className="text-slate-300 leading-relaxed">{visionData.analysis.summary}</p>
            {visionData.analysis.notable_elements.length > 0 ? (
              <div className="flex flex-wrap gap-1 pt-0.5">
                {visionData.analysis.notable_elements.slice(0, 6).map((el, i) => (
                  <span
                    key={i}
                    className="rounded border border-cyan-500/20 bg-slate-900 px-1.5 py-0.5 text-[10px] text-cyan-200/90"
                  >
                    {el}
                  </span>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}

        {/* Metadata / Error */}
        <div className="flex items-center justify-between text-[11px] text-slate-400">
          <span className="font-mono-tech">
            {displayShot ? `Captured ${formatTime(displayShot.timestamp)}` : 'Ready to capture'}
          </span>
          {displayShot ? (
            <span className="font-mono-tech text-slate-500">
              {(displayShot.bytes / 1024).toFixed(0)} KB JPEG
            </span>
          ) : null}
        </div>
        {error ? (
          <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-300">
            {error}
          </p>
        ) : null}
      </section>

      {/* Fullscreen Lightbox */}
      {zoomed && displayShot ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-4 backdrop-blur-sm"
          onClick={() => setZoomed(false)}
        >
          <div
            className="flynn-panel relative max-h-[92vh] max-w-[94vw] overflow-hidden rounded-2xl p-3"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-2 flex items-center justify-between px-1">
              <div className="flex items-center gap-2 text-xs text-cyan-200">
                <Monitor className="h-4 w-4 text-cyan-400" />
                <span>
                  Desktop Vision — {displayShot.width}×{displayShot.height} ({formatTime(displayShot.timestamp)})
                </span>
                {hoverPoint ? (
                  <span className="rounded border border-cyan-400/30 bg-cyan-500/10 px-2 py-0.5 font-mono-tech text-[11px]">
                    ({hoverPoint.x}, {hoverPoint.y})
                  </span>
                ) : null}
              </div>
              <button
                type="button"
                onClick={() => setZoomed(false)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <img
              src={`data:${displayShot.mime};base64,${displayShot.image}`}
              alt="Expanded desktop capture"
              onMouseMove={handleMouseMove}
              onClick={handleImageClick}
              className="max-h-[82vh] max-w-full cursor-crosshair rounded-xl object-contain"
            />
          </div>
        </div>
      ) : null}
    </>
  )
}
