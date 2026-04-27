import { NextRequest } from "next/server"

const TENDERS_API_PREFIX = "/api/v1"

function requireEnv(name: "TENDERS_SERVICE_URL" | "TENDERS_SERVICE_API_KEY"): string {
  const value = process.env[name]
  if (!value) {
    throw new Error(`${name} is not configured`)
  }
  return value
}

export function getTendersServiceBaseUrl(): string {
  return requireEnv("TENDERS_SERVICE_URL").replace(/\/+$/, "")
}

export function getTendersServiceApiKey(): string {
  return requireEnv("TENDERS_SERVICE_API_KEY")
}

export function buildTendersApiUrl(pathname: string, searchParams?: URLSearchParams): URL {
  const baseUrl = getTendersServiceBaseUrl()
  const normalizedPath = pathname.startsWith("/") ? pathname : `/${pathname}`
  const url = new URL(`${TENDERS_API_PREFIX}${normalizedPath}`, `${baseUrl}/`)
  if (searchParams) {
    url.search = searchParams.toString()
  }
  return url
}

function buildForwardHeaders(request: NextRequest): Headers {
  const headers = new Headers()
  for (const [key, value] of request.headers.entries()) {
    const lower = key.toLowerCase()
    if (lower === "host" || lower === "connection" || lower === "content-length") {
      continue
    }
    headers.set(key, value)
  }
  headers.set("x-api-key", getTendersServiceApiKey())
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

export async function proxyTendersRequest(request: NextRequest, downstreamPath: string): Promise<Response> {
  const targetUrl = buildTendersApiUrl(downstreamPath, request.nextUrl.searchParams)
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
