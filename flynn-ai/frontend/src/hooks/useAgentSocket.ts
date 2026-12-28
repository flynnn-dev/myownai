import { useEffect, useRef, useState } from 'react'
import { fetchSessionToken } from '../services/api'
import type {
  AgentExecutionItem,
  AgentTask,
  AutomationTask,
  DevCommandRecord,
  DevTask,
  NotificationItem,
  RecoveryNotice,
  ResearchTask,
  ScheduledTaskItem,
  WorkflowItem,
} from '../types/flynn'

interface AgentSocketMessage {
  event: string
  data?: {
    task?: AgentTask | null
    tasks?: AgentTask[]
    research_task?: ResearchTask | null
    dev_task?: DevTask | null
    automation_task?: AutomationTask | null
    workflow?: WorkflowItem | null
    schedule?: ScheduledTaskItem | null
    command?: DevCommandRecord | null
    agent_execution?: AgentExecutionItem | null
    notification?: NotificationItem | null
    command_id?: string
    stream?: string
    chunk?: string
    payload?: RecoveryNotice & Record<string, unknown>
  }
}

interface UseAgentSocketOptions {
  onTaskEvent: (task: AgentTask) => void
  onRecoveryNotice: (notice: RecoveryNotice) => void
  onTaskFinished: (task: AgentTask) => void
  onResearchEvent?: (task: ResearchTask) => void
  onDevTaskEvent?: (task: DevTask) => void
  onDevCommandEvent?: (cmd: DevCommandRecord) => void
  onDevCommandOutput?: (commandId: string, stream: string, chunk: string) => void
  onAutomationTaskEvent?: (task: AutomationTask) => void
  onWorkflowEvent?: (wf: WorkflowItem) => void
  onSchedulerEvent?: (s: ScheduledTaskItem) => void
  onAgentExecutionEvent?: (ex: AgentExecutionItem) => void
  onNotificationEvent?: (n: NotificationItem) => void
  onObservation?: () => void
}

export function useAgentSocket({
  onTaskEvent,
  onRecoveryNotice,
  onTaskFinished,
  onResearchEvent,
  onDevTaskEvent,
  onDevCommandEvent,
  onDevCommandOutput,
  onAutomationTaskEvent,
  onWorkflowEvent,
  onSchedulerEvent,
  onAgentExecutionEvent,
  onNotificationEvent,
  onObservation,
}: UseAgentSocketOptions) {
  const [connected, setConnected] = useState(false)
  const callbacksRef = useRef({
    onTaskEvent,
    onRecoveryNotice,
    onTaskFinished,
    onResearchEvent,
    onDevTaskEvent,
    onDevCommandEvent,
    onDevCommandOutput,
    onAutomationTaskEvent,
    onWorkflowEvent,
    onSchedulerEvent,
    onAgentExecutionEvent,
    onNotificationEvent,
    onObservation,
  })
  callbacksRef.current = {
    onTaskEvent,
    onRecoveryNotice,
    onTaskFinished,
    onResearchEvent,
    onDevTaskEvent,
    onDevCommandEvent,
    onDevCommandOutput,
    onAutomationTaskEvent,
    onWorkflowEvent,
    onSchedulerEvent,
    onAgentExecutionEvent,
    onNotificationEvent,
    onObservation,
  }

  useEffect(() => {
    let active = true
    let ws: WebSocket | null = null
    let reconnectTimer: number | null = null
    let pingTimer: number | null = null

    const connect = async () => {
      if (!active) return
      try {
        const token = await fetchSessionToken()
        if (!active) return
        const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
        const url = `${proto}//${window.location.host}/ws/agent?token=${encodeURIComponent(token)}`
        ws = new WebSocket(url)

        ws.onopen = () => {
          if (!active) return
          setConnected(true)
          pingTimer = window.setInterval(() => {
            if (ws && ws.readyState === WebSocket.OPEN) {
              ws.send('ping')
            }
          }, 15000)
        }

        ws.onmessage = (ev) => {
          try {
            const msg = JSON.parse(ev.data) as AgentSocketMessage
            const task = msg.data?.task
            if (task) {
              callbacksRef.current.onTaskEvent(task)
            }
            if (msg.data?.research_task) {
              callbacksRef.current.onResearchEvent?.(msg.data.research_task)
            }
            if (msg.data?.dev_task) {
              callbacksRef.current.onDevTaskEvent?.(msg.data.dev_task)
            }
            if (msg.data?.automation_task) {
              callbacksRef.current.onAutomationTaskEvent?.(msg.data.automation_task)
            }
            if (msg.data?.workflow) {
              callbacksRef.current.onWorkflowEvent?.(msg.data.workflow)
            }
            if (msg.data?.schedule) {
              callbacksRef.current.onSchedulerEvent?.(msg.data.schedule)
            }
            if (msg.data?.agent_execution) {
              callbacksRef.current.onAgentExecutionEvent?.(msg.data.agent_execution)
            }
            if (msg.data?.notification) {
              callbacksRef.current.onNotificationEvent?.(msg.data.notification)
            }
            if (msg.data?.command) {
              callbacksRef.current.onDevCommandEvent?.(msg.data.command)
            }
            if (msg.event === 'dev_command_output' && msg.data?.command_id && msg.data?.chunk) {
              callbacksRef.current.onDevCommandOutput?.(
                msg.data.command_id,
                msg.data.stream || 'stdout',
                msg.data.chunk,
              )
            }
            if (msg.event === 'recovery_notice' && msg.data?.payload) {
              callbacksRef.current.onRecoveryNotice(msg.data.payload)
            }
            if (msg.event === 'observation_created') {
              callbacksRef.current.onObservation?.()
            }
            if (msg.event === 'task_finished' && task) {
              callbacksRef.current.onTaskFinished(task)
            }
          } catch {
            // ignore malformed frames
          }
        }

        ws.onclose = async (ev) => {
          setConnected(false)
          if (pingTimer !== null) {
            window.clearInterval(pingTimer)
            pingTimer = null
          }
          if (ev.code === 4401) {
            await fetchSessionToken(true).catch(() => {})
          }
          if (active) {
            reconnectTimer = window.setTimeout(() => void connect(), 2500)
          }
        }

        ws.onerror = () => {
          ws?.close()
        }
      } catch {
        if (active) {
          reconnectTimer = window.setTimeout(() => void connect(), 3000)
        }
      }
    }

    void connect()

    return () => {
      active = false
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer)
      if (pingTimer !== null) window.clearInterval(pingTimer)
      ws?.close()
    }
  }, [])

  return { connected }
}
