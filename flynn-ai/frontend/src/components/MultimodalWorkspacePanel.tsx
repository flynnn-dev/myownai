import { useRef, useState } from 'react'
import { FileAudio, FileText, FileVideo, Image as ImageIcon, Loader2, ShieldAlert, Trash2, Upload } from 'lucide-react'
import type { MultimodalAsset } from '../types/flynn'

interface MultimodalWorkspacePanelProps {
  assets: MultimodalAsset[]
  busy: boolean
  onUpload: (file: File) => void
  onAnalyze: (assetId: string, prompt: string, task: string, acknowledged: boolean) => void
  onDelete: (assetUid: string) => void
}

export function MultimodalWorkspacePanel({
  assets,
  busy,
  onUpload,
  onAnalyze,
  onDelete,
}: MultimodalWorkspacePanelProps) {
  const fileRef = useRef<HTMLInputElement | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [prompt, setPrompt] = useState('')
  const [task, setTask] = useState('describe')
  const [ackDisclosure, setAckDisclosure] = useState(false)

  const active = assets.find((a) => a.asset_uid === selectedId) || assets[0] || null

  const iconFor = (kind: string) => {
    if (kind === 'image') return ImageIcon
    if (kind === 'audio') return FileAudio
    if (kind === 'video') return FileVideo
    return FileText
  }

  return (
    <div className="space-y-3.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-cyan-50">Multimodal Workspace</h3>
          <p className="text-[11px] text-slate-400">
            Upload images, PDFs, DOCX, code, audio, or video. Cloud upload disclosure is enforced before analysis.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <input
            ref={fileRef}
            type="file"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) {
                onUpload(f)
                setAckDisclosure(false)
              }
              e.target.value = ''
            }}
          />
          <button
            type="button"
            disabled={busy}
            onClick={() => fileRef.current?.click()}
            className="flynn-btn-primary inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium text-white disabled:opacity-50"
          >
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />}
            Upload File
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-12">
        {/* Asset List */}
        <div className="space-y-1.5 md:col-span-5">
          {assets.length === 0 ? (
            <div className="rounded-xl border border-dashed border-cyan-500/25 bg-slate-950/50 p-4 text-center text-[11px] text-slate-400">
              No uploaded assets yet. Select an image, PDF, DOCX, audio, or video file to inspect.
            </div>
          ) : (
            assets.map((a) => {
              const Icon = iconFor(a.kind)
              const selected = active?.asset_uid === a.asset_uid
              return (
                <div
                  key={a.asset_uid}
                  onClick={() => {
                    setSelectedId(a.asset_uid)
                    setTask(a.kind === 'document' ? 'summarize' : 'describe')
                  }}
                  className={`flex cursor-pointer items-center justify-between gap-2 rounded-xl border px-3 py-2 transition ${
                    selected
                      ? 'border-cyan-400/50 bg-cyan-500/15'
                      : 'border-cyan-500/15 bg-slate-950/60 hover:border-cyan-500/35'
                  }`}
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <Icon className="h-4 w-4 shrink-0 text-cyan-400" />
                    <div className="min-w-0">
                      <div className="truncate font-medium text-slate-100">{a.filename}</div>
                      <div className="text-[10px] text-slate-400 font-mono-tech">
                        {a.kind} · {(a.size_bytes / 1024).toFixed(1)} KB
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation()
                      onDelete(a.asset_uid)
                    }}
                    className="rounded p-1 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"
                    title="Delete asset"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              )
            })
          )}
        </div>

        {/* Disclosure & Analysis */}
        <div className="space-y-2.5 md:col-span-7">
          {active ? (
            <div className="space-y-2.5 rounded-xl border border-cyan-500/20 bg-slate-950/75 p-3">
              <div className="flex items-start gap-2 rounded-lg border border-amber-400/30 bg-amber-500/10 p-2.5 text-[11px] text-amber-100">
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
                <div>
                  <div className="font-semibold">Cloud Disclosure ({active.cloud_disclosure.destination})</div>
                  <div>{active.cloud_disclosure.data_sent}</div>
                  <div className="mt-0.5 text-amber-200/80">{active.cloud_disclosure.retention}</div>
                </div>
              </div>

              <label className="flex items-center gap-2 text-[11px] text-slate-200">
                <input
                  type="checkbox"
                  checked={ackDisclosure}
                  onChange={(e) => setAckDisclosure(e.target.checked)}
                  className="accent-cyan-400"
                />
                I understand what will be sent to the cloud AI model and approve analysis.
              </label>

              <div className="flex flex-wrap gap-2">
                <select
                  value={task}
                  onChange={(e) => setTask(e.target.value)}
                  className="rounded-lg border border-cyan-500/25 bg-slate-900 px-2 py-1.5 text-[11px] text-slate-100"
                >
                  {active.kind === 'image' ? (
                    <>
                      <option value="describe">Describe Image</option>
                      <option value="ocr">Extract Text (OCR)</option>
                      <option value="diagram">Explain Diagram</option>
                      <option value="ui">Identify UI Elements</option>
                      <option value="screenshot_error">Explain Screenshot Error</option>
                      <option value="code_screenshot">Explain Code Screenshot</option>
                    </>
                  ) : (
                    <>
                      <option value="summarize">Summarize</option>
                      <option value="qa">Answer Question</option>
                      <option value="sections">Identify Sections</option>
                    </>
                  )}
                </select>
                <input
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  placeholder="Optional question or focus..."
                  className="flex-1 rounded-lg border border-cyan-500/25 bg-slate-900 px-2.5 py-1.5 text-[11px] text-slate-100"
                />
                <button
                  type="button"
                  disabled={busy || !ackDisclosure}
                  onClick={() => onAnalyze(active.asset_uid, prompt, task, ackDisclosure)}
                  className="flynn-btn-primary rounded-lg px-3 py-1.5 font-medium text-white disabled:opacity-45"
                >
                  Analyze
                </button>
              </div>

              {active.analysis ? (
                <pre className="max-h-56 overflow-auto rounded-lg border border-cyan-500/15 bg-slate-950 p-2.5 font-mono-tech text-[11px] text-cyan-100">
                  {JSON.stringify(active.analysis, null, 2)}
                </pre>
              ) : null}
            </div>
          ) : null}
        </div>
      </div>
    </div>
  )
}
