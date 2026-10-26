import type {
  RealtyAiPromptsPayload,
  RealtyFilters,
  RealtyFiltersUpdatePayload,
  RealtyHealth,
  RealtyObjectsPage,
  RealtyObjectsQuery,
  RealtyPropertyDetail,
  RealtyRun,
  RealtyRunsPage,
  RealtySearchSettings,
} from "@/lib/realty-types"

const BFF = "/api/realty"

async function realtyFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${BFF}${path.startsWith("/") ? path : `/${path}`}`
  const headers = new Headers(init?.headers)
  if (init?.body && !headers.has("content-type")) {
    headers.set("content-type", "application/json")
  }
  const res = await fetch(url, { ...init, headers, cache: "no-store" })
  if (!res.ok) {
    const t = await res.text()
    throw new Error(t || `${res.status}`)
  }
  return (await res.json()) as T
}

function objectsQueryString(query: RealtyObjectsQuery = {}): string {
  const params = new URLSearchParams()
  if (query.source) params.set("source", query.source)
  if (query.today) params.set("today", "true")
  if (query.date_from) params.set("date_from", query.date_from)
  if (query.date_to) params.set("date_to", query.date_to)
  if (query.with_coords === false) params.set("with_coords", "false")
  if (query.search?.trim()) params.set("search", query.search.trim())
  if (query.limit != null) params.set("limit", String(query.limit))
  if (query.offset != null && query.offset > 0) params.set("offset", String(query.offset))
  const qs = params.toString()
  return qs ? `?${qs}` : ""
}

export function getRealtyHealth(): Promise<RealtyHealth> {
  return realtyFetch<RealtyHealth>("/health")
}

export function listRealtyRuns(limit = 30, offset = 0): Promise<RealtyRunsPage> {
  return realtyFetch<RealtyRunsPage>(`/runs?limit=${limit}&offset=${offset}`)
}

export function getRealtyRun(runId: number): Promise<RealtyRun> {
  return realtyFetch<RealtyRun>(`/runs/${runId}`)
}

export function getLatestRealtyRun(): Promise<RealtyRun> {
  return realtyFetch<RealtyRun>("/runs/latest")
}

export function getRealtySearchSettings(): Promise<RealtySearchSettings> {
  return realtyFetch<RealtySearchSettings>("/settings/search")
}

export function updateRealtySearchSettings(settings: RealtySearchSettings): Promise<{
  updated: boolean
  settings: RealtySearchSettings
}> {
  return realtyFetch("/settings/search", {
    method: "PUT",
    body: JSON.stringify(settings),
  })
}

export function getRealtyFilters(): Promise<RealtyFilters> {
  return realtyFetch<RealtyFilters>("/settings/filters")
}

export function updateRealtyFilters(payload: RealtyFiltersUpdatePayload): Promise<{
  updated: boolean
  filters: RealtyFilters
}> {
  return realtyFetch("/settings/filters", {
    method: "PUT",
    body: JSON.stringify(payload),
  })
}

export function updateRealtyAiPrompts(payload: RealtyAiPromptsPayload): Promise<{
  updated: boolean
} & RealtyAiPromptsPayload> {
  return realtyFetch("/settings/filters/ai-prompts", {
    method: "PATCH",
    body: JSON.stringify(payload),
  })
}

export function listRealtyObjects(query: RealtyObjectsQuery = {}): Promise<RealtyObjectsPage> {
  return realtyFetch<RealtyObjectsPage>(`/objects${objectsQueryString(query)}`)
}

export function getRealtyObject(objectId: number): Promise<RealtyPropertyDetail> {
  return realtyFetch<RealtyPropertyDetail>(`/objects/${objectId}`)
}

export async function downloadRealtyObjectsExcel(query: RealtyObjectsQuery = {}): Promise<void> {
  const url = `${BFF}/objects/export.xlsx${objectsQueryString({
    ...query,
    with_coords: undefined,
    limit: undefined,
    offset: undefined,
  })}`
  const res = await fetch(url, { cache: "no-store" })
  if (!res.ok) {
    const t = await res.text()
    throw new Error(t || `${res.status}`)
  }
  const blob = await res.blob()
  const cd = res.headers.get("content-disposition") || ""
  const match = /filename="?([^";]+)"?/i.exec(cd)
  const filename = match?.[1] || "realty_report.xlsx"
  const href = URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = href
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(href)
}
