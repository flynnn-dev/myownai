import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import {
  BookOpen,
  Bot,
  Camera,
  Check,
  Code2,
  Copy,
  Loader2,
  MessageSquarePlus,
  Mic,
  MicOff,
  Send,
  Sparkles,
  Terminal,
  User,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react'
import type { MicStatus, VoiceEngine } from '../hooks/useVoice'
import type { AgentTask, MessageItem, ResearchTask, TaskItem } from '../types/flynn'

interface ChatCenterProps {
  messages: MessageItem[]
  tasksById: Record<number, TaskItem>
  agentTasksById: Record<number, AgentTask>
  researchTasksById?: Record<number, ResearchTask>
  sending: boolean
  input: string
  attachScreenshot: boolean
  autonomousMode: boolean
  researchMode: boolean
  developerMode?: boolean
  automationMode?: boolean
  orchestrateMode?: boolean
  streamMode?: boolean
  streamingText?: string
  activeToolStatus?: string | null
  micStatus: MicStatus
  micError: string | null
  recognizedText: string
  voiceEngine: VoiceEngine
  speaking: boolean
  conversationTitle: string
  onInputChange: (val: string) => void
  onSend: () => void
  onNewConversation: () => void
  onToggleAttachScreenshot: () => void
  onToggleAutonomousMode: () => void
  onToggleResearchMode: () => void
  onToggleDeveloperMode?: () => void
  onToggleAutomationMode?: () => void
  onToggleOrchestrateMode?: () => void
  onToggleStreamMode?: () => void
  onToggleMic: () => void
  onClearMicError: () => void
  onSpeakMessage: (text: string) => void
  onStopSpeaking: () => void
  onSelectAgentTask?: (taskId: number) => void
  onSelectResearchTask?: (taskId: number) => void
}

const STARTER_PROMPTS = [
  'Research the latest Laravel documentation, find the installation instructions, compare the available methods, and prepare a report with source links.',
  'Open Notepad, write my project notes, save them on my desktop, and verify that the file exists.',
  'Flynn, open Notepad and write Hello, this is my personal AI.',
  'Take a screenshot of my desktop',
]

function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  } catch {
    return ''
  }
}

export function ChatCenter({
  messages,
  tasksById,
  agentTasksById,
  researchTasksById = {},
  sending,
  input,
  attachScreenshot,
  autonomousMode,
  researchMode,
  developerMode = false,
  automationMode = false,
  orchestrateMode = false,
  streamMode = false,
  streamingText = '',
  activeToolStatus = null,
  micStatus,
  micError,
  recognizedText,
  voiceEngine,
  speaking,
  conversationTitle,
  onInputChange,
  onSend,
  onNewConversation,
  onToggleAttachScreenshot,
  onToggleAutonomousMode,
  onToggleResearchMode,
  onToggleDeveloperMode,
  onToggleAutomationMode,
  onToggleOrchestrateMode,
  onToggleStreamMode,
  onToggleMic,
  onClearMicError,
  onSpeakMessage,
  onStopSpeaking,
  onSelectAgentTask,
  onSelectResearchTask,
}: ChatCenterProps) {
  const bottomRef = useRef<HTMLDivElement | null>(null)
  const textareaRef = useRef<HTMLTextAreaElement | null>(null)
  const [copiedId, setCopiedId] = useState<number | null>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages.length, sending])

  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 150)}px`
  }, [input])

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      if (!sending && input.trim()) {
        onSend()
      }
    }
  }

  const handleCopy = async (id: number, text: string) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedId(id)
      window.setTimeout(() => setCopiedId(null), 1500)
    } catch {
      // Clipboard may be blocked on non-secure origins; ignore cleanly.
    }
  }

  const isMicActive = micStatus === 'listening' || micStatus === 'recording'
  const micStatusLabel = {
    idle:
      voiceEngine === 'whisper'
        ? 'Mic ready (Whisper fallback)'
        : voiceEngine === 'browser'
          ? 'Mic ready (Browser Speech)'
          : 'Voice input unavailable',
    listening: 'Listening — speak your command...',
    recording: 'Recording audio — click mic to transcribe...',
    transcribing: 'Transcribing speech with Whisper...',
    error: 'Microphone error',
  }[micStatus]

  return (
    <section className="flynn-panel flex h-[640px] flex-col rounded-2xl lg:h-[calc(100vh-128px)] lg:min-h-[560px]">
      {/* Chat Header */}
      <div className="flex items-center justify-between gap-2 border-b border-cyan-500/15 px-4 py-3">
        <div className="flex items-center gap-2 min-w-0">
          <Sparkles className="h-4 w-4 shrink-0 text-cyan-400" />
          <h2 className="truncate text-sm font-semibold text-cyan-50">{conversationTitle}</h2>
        </div>

        <div className="flex items-center gap-2">
          {speaking ? (
            <button
              type="button"
              onClick={onStopSpeaking}
              className="inline-flex items-center gap-1 rounded-lg border border-amber-400/40 bg-amber-500/15 px-2.5 py-1 text-xs font-medium text-amber-200 hover:bg-amber-500/25"
            >
              <VolumeX className="h-3.5 w-3.5 animate-pulse" />
              Stop Speaking
            </button>
          ) : null}

          <button
            type="button"
            onClick={onNewConversation}
            className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/25 bg-slate-900/80 px-2.5 py-1 text-xs font-medium text-cyan-200 transition hover:border-cyan-400/50 hover:bg-slate-800"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
            New Chat
          </button>
        </div>
      </div>

      {/* Messages Feed */}
      <div className="flex-1 space-y-3.5 overflow-y-auto px-4 py-4">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-center px-4">
            <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl border border-cyan-400/35 bg-cyan-500/10 shadow-[0_0_28px_-6px_rgba(34,211,238,0.45)]">
              <Bot className="h-7 w-7 text-cyan-300" />
            </div>
            <h3 className="text-base font-semibold tracking-wide text-cyan-50">
              FLYNN Personal Operator Ready
            </h3>
            <p className="mt-1.5 max-w-md text-xs leading-relaxed text-slate-400">
              Give natural language instructions by typing or speaking. FLYNN plans safe desktop
              actions and waits for your explicit approval before touching mouse, keyboard, or apps.
            </p>
            <div className="mt-5 flex max-w-lg flex-wrap justify-center gap-2">
              {STARTER_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => onInputChange(prompt)}
                  className="rounded-xl border border-cyan-500/20 bg-slate-950/75 px-3 py-1.5 text-left text-xs text-cyan-200/90 transition hover:border-cyan-400/50 hover:bg-cyan-500/10"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => {
            if (msg.role === 'system') {
              return (
                <div
                  key={msg.id}
                  className="mx-auto flex max-w-2xl items-start gap-2 rounded-xl border border-cyan-500/20 bg-slate-950/80 px-3 py-2 text-[11px] text-slate-300"
                >
                  <Terminal className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-400" />
                  <div className="whitespace-pre-wrap leading-relaxed font-mono-tech">{msg.content}</div>
                </div>
              )
            }

            const isUser = msg.role === 'user'
            const linkedTask = msg.task_id ? tasksById[msg.task_id] : undefined
            const linkedAgentTask = msg.task_id ? agentTasksById[msg.task_id] : undefined
            const linkedResearchTask =
              msg.provider === 'research' && msg.task_id ? researchTasksById[msg.task_id] : undefined

            return (
              <div key={msg.id} className={`flex gap-3 ${isUser ? 'justify-end' : 'justify-start'}`}>
                {!isUser ? (
                  <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-cyan-400/35 bg-cyan-500/10 text-cyan-300">
                    <Bot className="h-4 w-4" />
                  </div>
                ) : null}

                <div
                  className={`group max-w-[82%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
                    isUser
                      ? 'border border-blue-400/35 bg-gradient-to-br from-cyan-600/30 to-blue-700/35 text-slate-50 shadow-[0_6px_20px_-8px_rgba(37,99,235,0.45)]'
                      : 'border border-cyan-500/20 bg-slate-950/85 text-slate-100'
                  }`}
                >
                  <div className="whitespace-pre-wrap break-words">{msg.content}</div>

                  {linkedTask ? (
                    <div className="mt-2 inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/30 bg-cyan-500/10 px-2 py-0.5 text-[11px] text-cyan-200">
                      <Terminal className="h-3 w-3" />
                      <span>
                        Action Plan #{linkedTask.id} · {linkedTask.status.replace('_', ' ')}
                      </span>
                    </div>
                  ) : null}

                  {linkedAgentTask ? (
                    <button
                      type="button"
                      onClick={() => onSelectAgentTask?.(linkedAgentTask.id)}
                      className="mt-2 inline-flex items-center gap-1.5 rounded-lg border border-blue-400/40 bg-blue-500/15 px-2.5 py-0.5 text-[11px] text-cyan-100 hover:bg-blue-500/25"
                    >
                      <Sparkles className="h-3 w-3 text-cyan-300" />
                      <span>
                        Autonomous Task #{linkedAgentTask.id} · {linkedAgentTask.status} (
                        {linkedAgentTask.progress_percent}%)
                      </span>
                    </button>
                  ) : null}

                  {linkedResearchTask ? (
                    <button
                      type="button"
                      onClick={() => onSelectResearchTask?.(linkedResearchTask.id)}
                      className="mt-2 inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-2.5 py-0.5 text-[11px] text-cyan-100 hover:bg-cyan-500/25"
                    >
                      <BookOpen className="h-3 w-3 text-cyan-300" />
                      <span>
                        Research #{linkedResearchTask.id} · {linkedResearchTask.status} (
                        {linkedResearchTask.sources.length} sources)
                      </span>
                    </button>
                  ) : null}

                  <div className="mt-1.5 flex items-center justify-between gap-3 text-[10px] text-slate-400">
                    <div className="flex items-center gap-2">
                      <span>{formatTime(msg.created_at)}</span>
                      {!isUser && msg.provider ? (
                        <span className="rounded bg-slate-900 px-1.5 py-0.5 font-mono-tech text-cyan-300/80">
                          {msg.provider === 'cloud'
                            ? (msg.model?.toLowerCase().includes('gemini') ? 'Gemini' : 'Cloud AI')
                            : msg.provider === 'local'
                              ? 'Ollama'
                              : msg.provider}
                          {msg.model ? ` · ${msg.model}` : ''}
                        </span>
                      ) : null}
                    </div>

                    {!isUser ? (
                      <div className="flex items-center gap-1 opacity-75 transition group-hover:opacity-100">
                        <button
                          type="button"
                          onClick={() => onSpeakMessage(msg.content)}
                          className="rounded p-1 hover:bg-slate-800 hover:text-cyan-300"
                          title="Read aloud"
                        >
                          <Volume2 className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleCopy(msg.id, msg.content)}
                          className="rounded p-1 hover:bg-slate-800 hover:text-cyan-300"
                          title="Copy reply"
                        >
                          {copiedId === msg.id ? (
                            <Check className="h-3 w-3 text-emerald-400" />
                          ) : (
                            <Copy className="h-3 w-3" />
                          )}
                        </button>
                      </div>
                    ) : null}
                  </div>
                </div>

                {isUser ? (
                  <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-blue-400/35 bg-blue-500/15 text-blue-300">
                    <User className="h-4 w-4" />
                  </div>
                ) : null}
              </div>
            )
          })
        )}

        {sending ? (
          <div className="flex items-start gap-3">
            <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-cyan-400/35 bg-cyan-500/10 text-cyan-300">
              <Bot className="h-4 w-4" />
            </div>
            <div className="max-w-[82%] space-y-1.5 rounded-2xl border border-cyan-500/20 bg-slate-950/85 px-4 py-2.5 text-xs text-cyan-100">
              {activeToolStatus ? (
                <div className="inline-flex items-center gap-1.5 rounded-md border border-cyan-400/30 bg-cyan-500/10 px-2 py-0.5 font-mono-tech text-[10px] text-cyan-200">
                  <Loader2 className="h-3 w-3 animate-spin text-cyan-300" />
                  {activeToolStatus}
                </div>
              ) : null}
              {streamingText ? (
                <div className="whitespace-pre-wrap break-words text-sm leading-relaxed text-slate-100">
                  {streamingText}
                </div>
              ) : (
                <div className="inline-flex items-center gap-2 text-cyan-200">
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-cyan-400" />
                  FLYNN is thinking...
                </div>
              )}
            </div>
          </div>
        ) : null}
        <div ref={bottomRef} />
      </div>

      {/* Voice Telemetry / Recognized Speech Strip */}
      {(micStatus !== 'idle' || recognizedText || micError) && (
        <div className="mx-4 mb-2 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-cyan-500/25 bg-slate-950/90 px-3 py-2 text-xs">
          <div className="flex items-center gap-2 min-w-0">
            <span
              className={`h-2 w-2 shrink-0 rounded-full ${
                isMicActive
                  ? 'bg-rose-500 animate-pulse'
                  : micStatus === 'transcribing'
                    ? 'bg-cyan-400 animate-pulse'
                    : micStatus === 'error'
                      ? 'bg-amber-400'
                      : 'bg-emerald-400'
              }`}
            />
            <span className="font-medium text-cyan-200">{micStatusLabel}</span>
            {recognizedText ? (
              <span className="truncate text-slate-300 italic">“{recognizedText}”</span>
            ) : null}
          </div>

          {micError ? (
            <div className="flex items-center gap-2 text-[11px] text-amber-300">
              <span>{micError}</span>
              <button type="button" onClick={onClearMicError} className="rounded p-0.5 hover:bg-slate-800">
                <X className="h-3 w-3" />
              </button>
            </div>
          ) : null}
        </div>
      )}

      {/* Composer */}
      <div className="border-t border-cyan-500/15 p-3">
        <div className="flex flex-col gap-2 rounded-2xl border border-cyan-500/25 bg-slate-950/90 p-2 focus-within:border-cyan-400/60 focus-within:shadow-[0_0_20px_-6px_rgba(34,211,238,0.45)]">
          {/* Compact mode pills row */}
          <div className="flex flex-wrap items-center gap-1 border-b border-cyan-500/10 pb-1.5">
            {/* Attach live desktop screenshot toggle */}
            <button
              type="button"
              onClick={onToggleAttachScreenshot}
              title={
                attachScreenshot
                  ? 'Live desktop screenshot WILL be sent with your message (click to disable)'
                  : 'Attach a desktop screenshot to your message (for vision models)'
              }
              className={`flex h-7 items-center gap-1 rounded-lg border px-2 text-[11px] font-medium transition ${
                attachScreenshot
                  ? 'border-cyan-400/60 bg-cyan-500/20 text-cyan-200'
                  : 'border-transparent text-slate-400 hover:bg-slate-900 hover:text-cyan-200'
              }`}
            >
              <Camera className="h-3.5 w-3.5" />
              <span>Shot</span>
            </button>

            {/* Autonomous Agent Plan mode toggle */}
            <button
              type="button"
              onClick={onToggleAutonomousMode}
              title={
                autonomousMode
                  ? 'Autonomous Multi-Step Agent mode ON (always generates verifiable Stage 2 plans)'
                  : 'Auto mode (click to force Stage 2 Autonomous Multi-Step planning)'
              }
              className={`flex h-7 items-center gap-1 rounded-lg border px-2 text-[11px] font-medium transition ${
                autonomousMode
                  ? 'border-cyan-400/60 bg-cyan-500/20 text-cyan-200'
                  : 'border-transparent text-slate-400 hover:bg-slate-900 hover:text-cyan-200'
              }`}
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>Agent</span>
            </button>

            {/* Web Research mode toggle */}
            <button
              type="button"
              onClick={onToggleResearchMode}
              title={
                researchMode
                  ? 'Web Research mode ON (searches web, extracts sources, produces cited report)'
                  : 'Click to force Web Research mode'
              }
              className={`flex h-7 items-center gap-1 rounded-lg border px-2 text-[11px] font-medium transition ${
                researchMode
                  ? 'border-blue-400/60 bg-blue-500/20 text-cyan-100'
                  : 'border-transparent text-slate-400 hover:bg-slate-900 hover:text-cyan-200'
              }`}
            >
              <BookOpen className="h-3.5 w-3.5" />
              <span>Research</span>
            </button>

            {/* Software Engineer mode toggle */}
            {onToggleDeveloperMode ? (
              <button
                type="button"
                onClick={onToggleDeveloperMode}
                title={
                  developerMode
                    ? 'Developer mode ON (creates software engineering plans in Developer Workspace)'
                    : 'Click to force Stage 4 Software Engineering planning'
                }
                className={`flex h-7 items-center gap-1 rounded-lg border px-2 text-[11px] font-medium transition ${
                  developerMode
                    ? 'border-emerald-400/60 bg-emerald-500/20 text-emerald-100'
                    : 'border-transparent text-slate-400 hover:bg-slate-900 hover:text-cyan-200'
                }`}
              >
                <Code2 className="h-3.5 w-3.5" />
                <span>Dev</span>
              </button>
            ) : null}

            {/* Automation & Productivity mode toggle */}
            {onToggleAutomationMode ? (
              <button
                type="button"
                onClick={onToggleAutomationMode}
                title={
                  automationMode
                    ? 'Automation mode ON (creates Stage 5 file/app/workflow automation plans)'
                    : 'Click to force Stage 5 Automation & Productivity planning'
                }
                className={`flex h-7 items-center gap-1 rounded-lg border px-2 text-[11px] font-medium transition ${
                  automationMode
                    ? 'border-amber-400/60 bg-amber-500/20 text-amber-100'
                    : 'border-transparent text-slate-400 hover:bg-slate-900 hover:text-cyan-200'
                }`}
              >
                <Sparkles className="h-3.5 w-3.5" />
                <span>Auto</span>
              </button>
            ) : null}

            {/* Stage 6 Multi-Agent Orchestrate toggle */}
            {onToggleOrchestrateMode ? (
              <button
                type="button"
                onClick={onToggleOrchestrateMode}
                title={
                  orchestrateMode
                    ? 'Orchestrate mode ON (routes through Stage 6 Multi-Agent Coordinator + verification)'
                    : 'Click to enable Stage 6 Multi-Agent Orchestration'
                }
                className={`flex h-7 items-center gap-1 rounded-lg border px-2 text-[11px] font-medium transition ${
                  orchestrateMode
                    ? 'border-violet-400/60 bg-violet-500/20 text-violet-100'
                    : 'border-transparent text-slate-400 hover:bg-slate-900 hover:text-cyan-200'
                }`}
              >
                <Bot className="h-3.5 w-3.5" />
                <span>Orch</span>
              </button>
            ) : null}

            {/* Stage 6 SSE Stream toggle */}
            {onToggleStreamMode ? (
              <button
                type="button"
                onClick={onToggleStreamMode}
                title={
                  streamMode
                    ? 'Streaming SSE mode ON (streams response chunks live)'
                    : 'Click to enable live SSE response streaming'
                }
                className={`flex h-7 items-center gap-1 rounded-lg border px-2 text-[11px] font-medium transition ${
                  streamMode
                    ? 'border-cyan-400/60 bg-cyan-500/20 text-cyan-100'
                    : 'border-transparent text-slate-400 hover:bg-slate-900 hover:text-cyan-200'
                }`}
              >
                <span>SSE</span>
              </button>
            ) : null}
          </div>

          <div className="flex items-end gap-2">
            <textarea
              ref={textareaRef}
              rows={1}
              value={input}
              onChange={(e) => onInputChange(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Command FLYNN... (Enter to send, Shift+Enter for new line)"
              className="max-h-[150px] min-w-0 flex-1 resize-none bg-transparent px-1 py-1.5 text-sm text-slate-100 placeholder-slate-500 outline-none"
          />

          {/* Microphone button */}
          <button
            type="button"
            onClick={onToggleMic}
            disabled={micStatus === 'transcribing'}
            title={micStatusLabel}
            className={`relative flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border transition ${
              isMicActive
                ? 'border-rose-400 bg-rose-500/20 text-rose-300'
                : micStatus === 'transcribing'
                  ? 'border-cyan-400/40 bg-cyan-500/15 text-cyan-300'
                  : 'border-cyan-500/20 bg-slate-900 text-cyan-300 hover:border-cyan-400/50 hover:bg-cyan-500/10'
            }`}
          >
            {isMicActive ? (
              <>
                <span className="animate-pulse-ring absolute inset-0 rounded-xl border border-rose-400" />
                <MicOff className="h-4 w-4" />
              </>
            ) : micStatus === 'transcribing' ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Mic className="h-4 w-4" />
            )}
          </button>

          {/* Send */}
          <button
            type="button"
            disabled={sending || !input.trim()}
            onClick={onSend}
            className="flynn-btn-primary flex h-9 items-center gap-1.5 rounded-xl px-3.5 text-xs font-semibold text-white transition disabled:cursor-not-allowed disabled:opacity-45"
          >
            {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            <span className="hidden sm:inline">Send</span>
          </button>
          </div>
        </div>
      </div>
    </section>
  )
}
