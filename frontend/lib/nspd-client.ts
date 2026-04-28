import { NextRequest } from "next/server"

const NSPD_API_PREFIX = "/api/v1"

function requireEnv(name: "NSPD_SERVICE_URL" | "NSPD_SERVICE_API_KEY"): string {
  const value = process.env[name]
  if (!value) {
    throw new Error(`${name} is not configured`)
  }
  return value
}

export function getNspdServiceBaseUrl(): string {
  return requireEnv("NSPD_SERVICE_URL").replace(/\/+$/, "")
}

export function getNspdServiceApiKey(): string {
  return requireEnv("NSPD_SERVICE_API_KEY")
}

export function buildNspdApiUrl(pathname: string, searchParams?: URLSearchParams): URL {
  const baseUrl = getNspdServiceBaseUrl()
  const normalizedPath = pathname.startsWith("/") ? pathname : `/${pathname}`
  const url = new URL(`${NSPD_API_PREFIX}${normalizedPath}`, `${baseUrl}/`)
  if (searchParams) {
    url.search = searchParams.toString()
  }
  return url
}

/** Статика FastAPI (`/storage/...`) не под `/api/v1`. */
export function buildNspdServiceRootUrl(pathname: string, searchParams?: URLSearchParams): URL {
  const baseUrl = getNspdServiceBaseUrl().replace(/\/+$/, "")
  const normalizedPath = pathname.startsWith("/") ? pathname : `/${pathname}`
  const url = new URL(normalizedPath, `${baseUrl}/`)
  if (searchParams) {
    url.search = searchParams.toString()
  }
  return url
}

function buildForwardHeaders(request: NextRequest): Headers {
  const headers = new Headers()
  const incoming = request.headers

  for (const [key, value] of incoming.entries()) {
    const lower = key.toLowerCase()
    if (lower === "host" || lower === "connection" || lower === "content-length") {
      continue
    }
    headers.set(key, value)
  }

  headers.set("x-api-key", getNspdServiceApiKey())
  return headers
}

function copyResponseHeaders(source: Headers): Headers {
  const headers = new Headers()
  for (const [key, value] of source.entries()) {
    const lower = key.toLowerCase()
    if (lower === "content-encoding" || lower === "transfer-encoding" || lower === "connection") {
      continue
    }
    headers.set(key, value)
  }
  return headers
}

export async function proxyNspdRequest(request: NextRequest, downstreamPath: string): Promise<Response> {
  const targetUrl = downstreamPath.startsWith("/storage/")
    ? buildNspdServiceRootUrl(downstreamPath, request.nextUrl.searchParams)
    : buildNspdApiUrl(downstreamPath, request.nextUrl.searchParams)
  const headers = buildForwardHeaders(request)

  const init: RequestInit & { duplex?: "half" } = {
    method: request.method,
    headers,
    redirect: "manual",
  }

  if (request.method !== "GET" && request.method !== "HEAD") {
    init.body = request.body
    init.duplex = "half"
  }

  const upstream = await fetch(targetUrl, init)
  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: copyResponseHeaders(upstream.headers),
  })
}

export function buildNspdRealtimeMetadata(token: string, socketOrigin: string, socketBasePath = "") {
  const normalizedOrigin = socketOrigin.replace(/\/+$/, "")
  const socketBase = normalizedOrigin.replace(/^http/i, "ws")
  const normalizedBasePath = socketBasePath
    ? `/${socketBasePath.replace(/^\/+|\/+$/g, "")}`
    : ""
  return {
    token,
    websocketUrl: `${socketBase}${normalizedBasePath}${NSPD_API_PREFIX}/tasks/ws/tasks?token=${encodeURIComponent(token)}`,
    socketIo: {
      origin: normalizedOrigin,
      path: `${normalizedBasePath}/ws/socket.io`,
      auth: { token },
    },
  }
}
