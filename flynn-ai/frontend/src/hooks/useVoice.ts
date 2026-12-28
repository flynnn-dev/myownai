import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../services/api'
import type { FlynnSettings } from '../types/flynn'

export type MicStatus = 'idle' | 'listening' | 'recording' | 'transcribing' | 'error'
export type VoiceEngine = 'browser' | 'whisper' | 'unavailable'

interface SpeechRecognitionAlternativeLike {
  transcript: string
  confidence: number
}

interface SpeechRecognitionResultLike {
  isFinal: boolean
  length: number
  [index: number]: SpeechRecognitionAlternativeLike
}

interface SpeechRecognitionEventLike extends Event {
  resultIndex: number
  results: {
    length: number
    [index: number]: SpeechRecognitionResultLike
  }
}

interface SpeechRecognitionErrorEventLike extends Event {
  error: string
  message?: string
}

interface SpeechRecognitionLike extends EventTarget {
  lang: string
  continuous: boolean
  interimResults: boolean
  maxAlternatives: number
  onstart: (() => void) | null
  onresult: ((ev: SpeechRecognitionEventLike) => void) | null
  onerror: ((ev: SpeechRecognitionErrorEventLike) => void) | null
  onend: (() => void) | null
  start(): void
  stop(): void
  abort(): void
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor
    webkitSpeechRecognition?: SpeechRecognitionCtor
  }
  return w.SpeechRecognition || w.webkitSpeechRecognition || null
}

function cleanSpeechText(text: string): string {
  // Strip JSON/markdown artifacts or excess whitespace so speech sounds natural.
  return text
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/\s+/g, ' ')
    .trim()
}

interface UseVoiceOptions {
  settings: FlynnSettings
  serverTranscriptionAvailable: boolean
  onTranscript: (text: string, autoSend: boolean) => void
}

export function useVoice({ settings, serverTranscriptionAvailable, onTranscript }: UseVoiceOptions) {
  const [micStatus, setMicStatus] = useState<MicStatus>('idle')
  const [micError, setMicError] = useState<string | null>(null)
  const [recognizedText, setRecognizedText] = useState('')
  const [speaking, setSpeaking] = useState(false)
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([])
  const [forceWhisper, setForceWhisper] = useState(false)
  const [inputDevices, setInputDevices] = useState<MediaDeviceInfo[]>([])
  const [outputDevices, setOutputDevices] = useState<MediaDeviceInfo[]>([])

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const chunksRef = useRef<BlobPart[]>([])
  const finalBufferRef = useRef('')
  const onTranscriptRef = useRef(onTranscript)
  const settingsRef = useRef(settings)
  onTranscriptRef.current = onTranscript
  settingsRef.current = settings

  const browserSpeechSupported = typeof window !== 'undefined' && getSpeechRecognitionCtor() !== null
  const mediaRecorderSupported =
    typeof window !== 'undefined' &&
    typeof navigator !== 'undefined' &&
    Boolean(navigator.mediaDevices?.getUserMedia) &&
    typeof MediaRecorder !== 'undefined'
  const ttsSupported = typeof window !== 'undefined' && 'speechSynthesis' in window

  const engine: VoiceEngine =
    browserSpeechSupported && !forceWhisper
      ? 'browser'
      : mediaRecorderSupported && serverTranscriptionAvailable
        ? 'whisper'
        : browserSpeechSupported
          ? 'browser'
          : 'unavailable'

  useEffect(() => {
    if (!ttsSupported) return
    const loadVoices = () => {
      const list = window.speechSynthesis.getVoices()
      if (list.length > 0) setVoices(list)
    }
    loadVoices()
    window.speechSynthesis.addEventListener('voiceschanged', loadVoices)
    return () => {
      window.speechSynthesis.removeEventListener('voiceschanged', loadVoices)
    }
  }, [ttsSupported])

  useEffect(() => {
    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.enumerateDevices) return
    const refreshDevices = async () => {
      try {
        const list = await navigator.mediaDevices.enumerateDevices()
        setInputDevices(list.filter((d) => d.kind === 'audioinput'))
        setOutputDevices(list.filter((d) => d.kind === 'audiooutput'))
      } catch {
        // ignore device enumeration denial
      }
    }
    void refreshDevices()
  }, [])

  const stopSpeaking = useCallback(() => {
    if (!ttsSupported) return
    window.speechSynthesis.cancel()
    setSpeaking(false)
    void api.voiceInterrupt('user').catch(() => {})
  }, [ttsSupported])

  const speak = useCallback(
    (rawText: string, force = false) => {
      if (!ttsSupported) return
      if (!force && !settingsRef.current.tts_enabled) return
      const clean = cleanSpeechText(rawText)
      if (!clean) return

      window.speechSynthesis.cancel()
      const utterance = new SpeechSynthesisUtterance(clean)
      utterance.lang = settingsRef.current.voice_language || 'en-US'
      utterance.rate = settingsRef.current.tts_rate ?? 1.0
      utterance.pitch = settingsRef.current.tts_pitch ?? 1.0

      const allVoices = window.speechSynthesis.getVoices()
      if (settingsRef.current.tts_voice) {
        const chosen = allVoices.find((v) => v.name === settingsRef.current.tts_voice)
        if (chosen) utterance.voice = chosen
      } else {
        const langPrefix = (settingsRef.current.voice_language || 'en').split('-')[0].toLowerCase()
        const preferred =
          allVoices.find((v) => v.lang.toLowerCase().startsWith(langPrefix) && v.localService) ||
          allVoices.find((v) => v.lang.toLowerCase().startsWith(langPrefix))
        if (preferred) utterance.voice = preferred
      }

      utterance.onstart = () => setSpeaking(true)
      utterance.onend = () => setSpeaking(false)
      utterance.onerror = () => setSpeaking(false)
      window.speechSynthesis.speak(utterance)
    },
    [ttsSupported],
  )

  const cleanupMediaStream = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop())
      streamRef.current = null
    }
  }, [])

  const startWhisperRecording = useCallback(async () => {
    if (!mediaRecorderSupported || !serverTranscriptionAvailable) {
      setMicStatus('error')
      setMicError(
        'Voice input requires Chrome/Edge speech recognition or OPENAI_API_KEY for Whisper fallback.',
      )
      return
    }
    setMicError(null)
    setRecognizedText('')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      streamRef.current = stream
      const mimeType = MediaRecorder.isTypeSupported('audio/webm') ? 'audio/webm' : ''
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream)
      chunksRef.current = []
      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data)
      }
      recorder.onstop = async () => {
        cleanupMediaStream()
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || 'audio/webm' })
        chunksRef.current = []
        if (blob.size < 200) {
          setMicStatus('idle')
          return
        }
        setMicStatus('transcribing')
        try {
          const { text } = await api.transcribeAudio(blob, settingsRef.current.voice_language)
          const trimmed = text.trim()
          setRecognizedText(trimmed)
          setMicStatus('idle')
          if (trimmed) {
            onTranscriptRef.current(trimmed, settingsRef.current.voice_auto_send)
          }
        } catch (err) {
          setMicStatus('error')
          setMicError(err instanceof Error ? err.message : 'Speech transcription failed.')
        }
      }
      recorderRef.current = recorder
      recorder.start()
      setMicStatus('recording')
    } catch (err) {
      cleanupMediaStream()
      setMicStatus('error')
      setMicError(
        err instanceof Error
          ? `Microphone access failed: ${err.message}`
          : 'Could not access microphone.',
      )
    }
  }, [cleanupMediaStream, mediaRecorderSupported, serverTranscriptionAvailable])

  const startBrowserRecognition = useCallback(() => {
    const Ctor = getSpeechRecognitionCtor()
    if (!Ctor) {
      if (serverTranscriptionAvailable && mediaRecorderSupported) {
        setForceWhisper(true)
        void startWhisperRecording()
      } else {
        setMicStatus('error')
        setMicError('Browser SpeechRecognition is unavailable. Use Chrome/Edge or set OPENAI_API_KEY.')
      }
      return
    }

    setMicError(null)
    setRecognizedText('')
    finalBufferRef.current = ''

    const rec = new Ctor()
    rec.lang = settingsRef.current.voice_language || 'en-US'
    rec.continuous = false
    rec.interimResults = true
    rec.maxAlternatives = 1

    rec.onstart = () => {
      setMicStatus('listening')
    }

    rec.onresult = (event) => {
      let interim = ''
      let finals = finalBufferRef.current
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const res = event.results[i]
        const text = res[0]?.transcript || ''
        if (res.isFinal) {
          finals = (finals + ' ' + text).trim()
        } else {
          interim += text
        }
      }
      finalBufferRef.current = finals
      setRecognizedText([finals, interim].filter(Boolean).join(' ').trim())
    }

    rec.onerror = (event) => {
      if (event.error === 'aborted') {
        setMicStatus('idle')
        return
      }
      // If Chromium's cloud speech service is unreachable/blocked, switch to Whisper fallback if available.
      if (
        (event.error === 'network' || event.error === 'service-not-allowed') &&
        serverTranscriptionAvailable &&
        mediaRecorderSupported
      ) {
        recognitionRef.current = null
        setForceWhisper(true)
        setMicError('Browser speech service unreachable — switched to Whisper microphone recording.')
        void startWhisperRecording()
        return
      }
      const friendly: Record<string, string> = {
        'not-allowed': 'Microphone permission denied in browser.',
        'no-speech': 'No speech detected. Try speaking closer to the microphone.',
        'audio-capture': 'No microphone device found.',
        network: 'Browser speech recognition needs internet access (or enable Whisper fallback with OPENAI_API_KEY).',
      }
      setMicStatus('error')
      setMicError(friendly[event.error] || `Speech error: ${event.error}`)
    }

    rec.onend = () => {
      recognitionRef.current = null
      const finalText = finalBufferRef.current.trim()
      finalBufferRef.current = ''
      setMicStatus((prev) => (prev === 'error' || prev === 'recording' || prev === 'transcribing' ? prev : 'idle'))
      if (finalText) {
        setRecognizedText(finalText)
        onTranscriptRef.current(finalText, settingsRef.current.voice_auto_send)
      }
    }

    recognitionRef.current = rec
    try {
      rec.start()
    } catch (err) {
      recognitionRef.current = null
      setMicStatus('error')
      setMicError(err instanceof Error ? err.message : 'Could not start speech recognition.')
    }
  }, [mediaRecorderSupported, serverTranscriptionAvailable, startWhisperRecording])

  const stopListening = useCallback(() => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop()
      } catch {
        recognitionRef.current.abort()
      }
    }
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      recorderRef.current.stop()
    }
  }, [])

  const toggleMic = useCallback(() => {
    // Interrupt FLYNN's speech as soon as the user engages the microphone.
    stopSpeaking()
    if (micStatus === 'listening' || micStatus === 'recording') {
      stopListening()
      return
    }
    if (micStatus === 'transcribing') return
    if (forceWhisper && serverTranscriptionAvailable && mediaRecorderSupported) {
      void startWhisperRecording()
      return
    }
    if (browserSpeechSupported) {
      startBrowserRecognition()
    } else if (serverTranscriptionAvailable && mediaRecorderSupported) {
      void startWhisperRecording()
    } else {
      setMicStatus('error')
      setMicError(
        'Speech recognition is unavailable in this browser. Use Chrome/Edge or configure OPENAI_API_KEY for Whisper fallback.',
      )
    }
  }, [
    browserSpeechSupported,
    forceWhisper,
    mediaRecorderSupported,
    micStatus,
    serverTranscriptionAvailable,
    startBrowserRecognition,
    startWhisperRecording,
    stopListening,
    stopSpeaking,
  ])

  const clearMicError = useCallback(() => {
    setMicError(null)
    if (micStatus === 'error') setMicStatus('idle')
  }, [micStatus])

  useEffect(() => {
    return () => {
      if (recognitionRef.current) recognitionRef.current.abort()
      if (recorderRef.current && recorderRef.current.state !== 'inactive') {
        recorderRef.current.stop()
      }
      cleanupMediaStream()
      if (ttsSupported) window.speechSynthesis.cancel()
    }
  }, [cleanupMediaStream, ttsSupported])

  return {
    micStatus,
    micError,
    recognizedText,
    speaking,
    voices,
    inputDevices,
    outputDevices,
    engine,
    ttsSupported,
    forceWhisper,
    setForceWhisper,
    toggleMic,
    stopListening,
    speak,
    stopSpeaking,
    clearMicError,
  }
}
