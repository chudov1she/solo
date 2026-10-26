import { NextRequest } from "next/server"

const REALTY_API_PREFIX = "/api"

function requireEnv(name: "REALTY_SERVICE_URL" | "REALTY_SERVICE_API_TOKEN"): string {
  const value = process.env[name]
  if (!value) {
    throw new Error(`${name} is not configured`)
  }
  return value
}

export function getRealtyServiceBaseUrl(): string {
  return requireEnv("REALTY_SERVICE_URL").replace(/\/+$/, "")
}

export function getRealtyServiceApiToken(): string {
  return requireEnv("REALTY_SERVICE_API_TOKEN")
}

export function buildRealtyApiUrl(pathname: string, searchParams?: URLSearchParams): URL {
  const baseUrl = getRealtyServiceBaseUrl()
  const normalizedPath = pathname.startsWith("/") ? pathname : `/${pathname}`
  const url = new URL(`${REALTY_API_PREFIX}${normalizedPath}`, `${baseUrl}/`)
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
  headers.set("authorization", `Bearer ${getRealtyServiceApiToken()}`)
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

export async function proxyRealtyRequest(request: NextRequest, downstreamPath: string): Promise<Response> {
  const targetUrl = buildRealtyApiUrl(downstreamPath, request.nextUrl.searchParams)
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
