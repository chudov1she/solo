"use client"

import * as React from "react"

import { fetchParseState } from "@/lib/tenders-admin-api"
import type { ParseStatePayload } from "@/lib/tenders-types"

type WsMode = "off" | "connecting" | "open" | "error"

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
 * Один запрос состояния при монтировании + опционально WebSocket.
 * Без интервального polling: обновление вручную через `refresh()` или по сообщениям WS.
 */
export function useTendersParseState() {
  const [state, setState] = React.useState<ParseStatePayload | null>(null)
  const [wsMode, setWsMode] = React.useState<WsMode>("off")
  const [error, setError] = React.useState<string | null>(null)

  const refresh = React.useCallback(async () => {
    try {
      const data = await fetchParseState()
      setState(data)
      setError(null)
      return data
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Ошибка загрузки состояния"
      setError(msg)
      throw e
    }
  }, [])

  React.useEffect(() => {
    void refresh().catch(() => {
      /* error в state */
    })
  }, [refresh])

  React.useEffect(() => {
    const wsUrl = buildWsUrl()
    if (!wsUrl) {
      setWsMode("off")
      return
    }

    let ws: WebSocket | null = null
    let reconnectTimer: NodeJS.Timeout | null = null
    let reconnectAttempts = 0
    const MAX_RECONNECT_ATTEMPTS = 10
    const RECONNECT_DELAY = 3000

    function connect() {
      if (reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
        setWsMode("error")
        setError("Не удалось подключиться к WebSocket после нескольких попыток")
        return
      }

      setWsMode("connecting")
      ws = new WebSocket(wsUrl!)

      ws.onopen = () => {
        setWsMode("open")
        setError(null)
        reconnectAttempts = 0
      }

      ws.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data as string) as ParseStatePayload
          setState(data)
        } catch {
          /* ignore */
        }
      }

      ws.onerror = () => {
        setWsMode("error")
      }

      ws.onclose = () => {
        setWsMode((m) => (m === "open" ? "off" : m))
        
        // Автоматическое переподключение
        if (reconnectAttempts < MAX_RECONNECT_ATTEMPTS) {
          reconnectAttempts++
          reconnectTimer = setTimeout(() => {
            connect()
          }, RECONNECT_DELAY)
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

  const connectionLabel =
    wsMode === "open" ? "WebSocket" : wsMode === "connecting" ? "WS…" : wsMode === "error" ? "WS ошибка" : "без WS"

  return { state, wsMode, error, refresh, connectionLabel }
}
