"use client"

import * as React from "react"

export type WsMessageHandler = (data: any) => void

function buildWsUrl(): string | null {
  const base = process.env.NEXT_PUBLIC_TENDERS_WS_URL?.replace(/\/+$/, "")
  const key = process.env.NEXT_PUBLIC_TENDERS_SERVICE_API_KEY
  if (!base || !key) {
    return null
  }
  const path = "/api/v1/realtime/parse-state/ws"
  const sep = base.startsWith("wss:") ? "wss" : "ws"
  const hostPath = base.replace(/^wss?:\/\//, "")
  return `${sep}://${hostPath}${path}?api_key=${encodeURIComponent(key)}`
}

/**
 * WebSocket хук с автоматическим переподключением.
 * Переподключается при разрыве соединения с экспоненциальной задержкой.
 */
export function useTendersWebSocket(onMessage: WsMessageHandler) {
  const [isConnected, setIsConnected] = React.useState(false)
  const onMessageRef = React.useRef(onMessage)

  React.useEffect(() => {
    onMessageRef.current = onMessage
  }, [onMessage])

  React.useEffect(() => {
    const wsUrl = buildWsUrl()
    if (!wsUrl) return
    const resolvedWsUrl = wsUrl

    let ws: WebSocket | null = null
    let reconnectTimer: NodeJS.Timeout | null = null
    let reconnectAttempts = 0
    const MAX_RECONNECT_ATTEMPTS = 10
    const BASE_DELAY = 2000

    function connect() {
      if (reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
        setIsConnected(false)
        return
      }

      ws = new WebSocket(resolvedWsUrl)

      ws.onopen = () => {
        setIsConnected(true)
        reconnectAttempts = 0
      }

      ws.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data as string)
          onMessageRef.current(data)
        } catch {
          /* ignore */
        }
      }

      ws.onerror = () => {
        setIsConnected(false)
      }

      ws.onclose = () => {
        setIsConnected(false)
        
        // Автоматическое переподключение с экспоненциальной задержкой
        if (reconnectAttempts < MAX_RECONNECT_ATTEMPTS) {
          const delay = BASE_DELAY * Math.pow(1.5, reconnectAttempts)
          reconnectAttempts++
          reconnectTimer = setTimeout(() => {
            connect()
          }, Math.min(delay, 30000)) // Максимум 30 секунд
        }
      }
    }

    connect()

    return () => {
      if (reconnectTimer) {
        clearTimeout(reconnectTimer)
      }
      if (ws) {
        ws.close()
      }
    }
  }, [])

  return { isConnected }
}
