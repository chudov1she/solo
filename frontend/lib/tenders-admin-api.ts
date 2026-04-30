import type {
  ParseRunRow,
  ParseStatePayload,
  PlatformRow,
  PlatformFreshnessRow,
  RunTriggerResponse,
  ServiceSettings,
  ServiceSettingsPatch,
  TenderTaskRow,
  LlmProfileRow,
  LlmProfileCreate,
  LlmProfilePatch,
  LlmTestResponse,
  RegexRuleRow,
  RegexRuleCreate,
  RegexRulePatch,
  RegexTestResponse,
  SchedulerJobRow,
  SchedulerJobCreate,
  SchedulerJobPatch,
  RunPlatformStat,
  RunItem,
  RunLogEntry,
} from "@/lib/tenders-types"

const BFF = "/api/tenders"

async function tendersFetch<T>(path: string, init?: RequestInit): Promise<T> {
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
  if (res.status === 204) {
    return undefined as T
  }
  return (await res.json()) as T
}

export async function fetchParseState(): Promise<ParseStatePayload> {
  const res = await fetch("/api/tenders/realtime/parse-state", { cache: "no-store" })
  if (!res.ok) {
    throw new Error(await res.text())
  }
  return res.json() as Promise<ParseStatePayload>
}

/** Пути без префикса /api/v1 — его добавляет buildTendersApiUrl на стороне прокси. */
export function getTendersSettings(): Promise<ServiceSettings> {
  return tendersFetch<ServiceSettings>("/settings")
}

export function patchTendersSettings(body: ServiceSettingsPatch): Promise<ServiceSettings> {
  return tendersFetch<ServiceSettings>("/settings", { method: "PATCH", body: JSON.stringify(body) })
}

export function listPlatforms(): Promise<PlatformRow[]> {
  return tendersFetch<PlatformRow[]>("/platforms")
}

export function patchPlatform(
  code: string,
  body: Partial<{ enabled: boolean; days_back: number; display_name: string; config_json: string | null }>,
): Promise<PlatformRow> {
  return tendersFetch<PlatformRow>(`/platforms/${encodeURIComponent(code)}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  })
}

export function listPlatformFreshness(
  warningHours = 24,
  errorHours = 48,
  enabledOnly = true,
): Promise<PlatformFreshnessRow[]> {
  const params = new URLSearchParams({
    warning_hours: String(warningHours),
    error_hours: String(errorHours),
    enabled_only: String(enabledOnly),
  })
  return tendersFetch<PlatformFreshnessRow[]>(`/platforms/freshness?${params.toString()}`)
}

export function listRuns(limit = 30): Promise<ParseRunRow[]> {
  return tendersFetch<ParseRunRow[]>(`/runs?limit=${limit}&offset=0`)
}

export function listTasks(limit = 100): Promise<TenderTaskRow[]> {
  return tendersFetch<TenderTaskRow[]>(`/tasks?limit=${limit}&offset=0`)
}

export function createTask(body: {
  name: string
  platform_codes: string[]
  days_overrides?: Record<string, number>
}): Promise<TenderTaskRow> {
  return tendersFetch<TenderTaskRow>("/tasks", { method: "POST", body: JSON.stringify(body) })
}

export function deleteTask(taskId: number): Promise<void> {
  return tendersFetch<void>(`/tasks/${taskId}`, { method: "DELETE" })
}

export function triggerRun(wait = false, taskId?: number | null): Promise<RunTriggerResponse> {
  return tendersFetch<RunTriggerResponse>("/runs", {
    method: "POST",
    body: JSON.stringify({ wait, task_id: taskId ?? undefined }),
  })
}

export function listLlmProfiles(): Promise<LlmProfileRow[]> {
  return tendersFetch<LlmProfileRow[]>("/llm-profiles")
}

export function createLlmProfile(body: LlmProfileCreate): Promise<LlmProfileRow> {
  return tendersFetch<LlmProfileRow>("/llm-profiles", { method: "POST", body: JSON.stringify(body) })
}

export function patchLlmProfile(profileId: number, body: LlmProfilePatch): Promise<LlmProfileRow> {
  return tendersFetch<LlmProfileRow>(`/llm-profiles/${profileId}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  })
}

export function testLlmProfile(profileId: number, names: string[]): Promise<LlmTestResponse> {
  return tendersFetch<LlmTestResponse>(`/llm-profiles/${profileId}/test`, {
    method: "POST",
    body: JSON.stringify({ names }),
  })
}

export function listRegexRules(category?: string): Promise<RegexRuleRow[]> {
  const url = category ? `/regex-filters?category=${encodeURIComponent(category)}` : "/regex-filters"
  return tendersFetch<RegexRuleRow[]>(url)
}

export function createRegexRule(body: RegexRuleCreate): Promise<RegexRuleRow> {
  return tendersFetch<RegexRuleRow>("/regex-filters", { method: "POST", body: JSON.stringify(body) })
}

export function patchRegexRule(ruleId: number, body: RegexRulePatch): Promise<RegexRuleRow> {
  return tendersFetch<RegexRuleRow>(`/regex-filters/${ruleId}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  })
}

export function deleteRegexRule(ruleId: number): Promise<void> {
  return tendersFetch<void>(`/regex-filters/${ruleId}`, { method: "DELETE" })
}

export function testRegexRules(text: string, category?: string): Promise<RegexTestResponse> {
  return tendersFetch<RegexTestResponse>("/regex-filters/test", {
    method: "POST",
    body: JSON.stringify({ text, category: category ?? null }),
  })
}

export function listSchedulerJobs(): Promise<SchedulerJobRow[]> {
  return tendersFetch<SchedulerJobRow[]>("/scheduler/jobs")
}

export function getSchedulerJob(jobId: number): Promise<SchedulerJobRow> {
  return tendersFetch<SchedulerJobRow>(`/scheduler/jobs/${jobId}`)
}

export function createSchedulerJob(body: SchedulerJobCreate): Promise<SchedulerJobRow> {
  return tendersFetch<SchedulerJobRow>("/scheduler/jobs", { method: "POST", body: JSON.stringify(body) })
}

export function patchSchedulerJob(jobId: number, body: SchedulerJobPatch): Promise<SchedulerJobRow> {
  return tendersFetch<SchedulerJobRow>(`/scheduler/jobs/${jobId}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  })
}

export function deleteSchedulerJob(jobId: number): Promise<void> {
  return tendersFetch<void>(`/scheduler/jobs/${jobId}`, { method: "DELETE" })
}

export function triggerSchedulerJob(jobId: number): Promise<{ message: string }> {
  return tendersFetch<{ message: string }>(`/scheduler/jobs/${jobId}/trigger`, { method: "POST" })
}

export function getRunDetails(runId: number): Promise<ParseRunRow> {
  return tendersFetch<ParseRunRow>(`/runs/${runId}`)
}

export function getRunPlatformStats(runId: number): Promise<RunPlatformStat[]> {
  return tendersFetch<RunPlatformStat[]>(`/runs/${runId}/platform-stats`)
}

export type GetRunItemsParams = {
  limit?: number
  offset?: number
  search?: string
  platform?: string
  /** all | passed | rejected */
  selected?: string
  /** selected_first | id */
  sort?: string
}

export function getRunItems(
  runId: number,
  limitOrParams: number | GetRunItemsParams = 100,
  offset = 0,
): Promise<{ items: RunItem[]; total: number; limit: number; offset: number }> {
  const params = new URLSearchParams()
  if (typeof limitOrParams === "object" && limitOrParams !== null) {
    const p = limitOrParams
    params.set("limit", String(p.limit ?? 100))
    params.set("offset", String(p.offset ?? 0))
    if (p.search?.trim()) params.set("search", p.search.trim())
    if (p.platform?.trim()) params.set("platform", p.platform.trim())
    if (p.selected) params.set("selected", p.selected)
    if (p.sort) params.set("sort", p.sort)
  } else {
    const lim = typeof limitOrParams === "number" ? limitOrParams : 100
    params.set("limit", String(lim))
    params.set("offset", String(offset))
  }
  return tendersFetch<{ items: RunItem[]; total: number; limit: number; offset: number }>(
    `/runs/${runId}/items?${params.toString()}`,
  )
}

export function getRunLogs(runId: number, limit = 500): Promise<RunLogEntry[]> {
  return tendersFetch<RunLogEntry[]>(`/runs/${runId}/logs?limit=${limit}`)
}

export function getRunExportDownloadHref(runId: number): string {
  return `${BFF}/runs/${runId}/export-file`
}

export function deleteRun(runId: number): Promise<void> {
  return tendersFetch<void>(`/runs/${runId}`, { method: "DELETE" })
}
