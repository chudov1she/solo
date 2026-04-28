import type { NspdTask, NspdTaskSourcePreview } from "@/lib/nspd-task-types"

const PREFIX = "/api/nspd"

/** URL для <img> в превью: абсолютный http(s) или `/storage/...` → через BFF. */
export function nspdPreviewAssetSrc(cell: string): string | null {
  const v = cell.trim()
  if (!v || v === "Да") return null
  if (/^https?:\/\//i.test(v)) return v
  if (v.startsWith("/storage/")) return `${PREFIX}${v}`
  return null
}

async function readErrorMessage(response: Response): Promise<string> {
  try {
    const data = (await response.json()) as { message?: string; detail?: unknown }
    if (typeof data.message === "string" && data.message.trim()) {
      return data.message
    }
    if (typeof data.detail === "string") {
      return data.detail
    }
    if (Array.isArray(data.detail)) {
      const first = data.detail[0] as { msg?: string } | undefined
      if (first && typeof first.msg === "string") {
        return first.msg
      }
    }
  } catch {
    // ignore
  }
  return response.statusText || `HTTP ${response.status}`
}

export async function listNspdTasks(): Promise<NspdTask[]> {
  const response = await fetch(`${PREFIX}/tasks`, { cache: "no-store" })
  if (!response.ok) {
    throw new Error(await readErrorMessage(response))
  }
  return (await response.json()) as NspdTask[]
}

export async function getNspdTask(taskId: string): Promise<NspdTask> {
  const response = await fetch(`${PREFIX}/tasks/${encodeURIComponent(taskId)}`, { cache: "no-store" })
  if (!response.ok) {
    throw new Error(await readErrorMessage(response))
  }
  return (await response.json()) as NspdTask
}

export async function previewNspdTaskText(sourceText: string): Promise<NspdTaskSourcePreview> {
  const body = new FormData()
  body.append("source_text", sourceText)
  return previewNspdTaskSource(body)
}

export async function previewNspdTaskFiles(files: File[]): Promise<NspdTaskSourcePreview> {
  const body = new FormData()
  files.forEach((file) => body.append("files", file))
  return previewNspdTaskSource(body)
}

async function previewNspdTaskSource(body: FormData): Promise<NspdTaskSourcePreview> {
  const response = await fetch(`${PREFIX}/tasks/preview`, {
    method: "POST",
    body,
  })
  if (!response.ok) {
    throw new Error(await readErrorMessage(response))
  }
  return (await response.json()) as NspdTaskSourcePreview
}

export async function createNspdTaskFromText(sourceText: string): Promise<NspdTask> {
  const body = new FormData()
  body.append("source", "text")
  body.append("source_text", sourceText)
  return postNspdTask(body)
}

export async function createNspdTaskFromFiles(files: File[]): Promise<NspdTask> {
  const body = new FormData()
  body.append("source", "file")
  files.forEach((file) => body.append("files", file))
  return postNspdTask(body)
}

async function postNspdTask(body: FormData): Promise<NspdTask> {
  const response = await fetch(`${PREFIX}/tasks`, {
    method: "POST",
    body,
  })
  if (!response.ok) {
    throw new Error(await readErrorMessage(response))
  }
  return (await response.json()) as NspdTask
}

export async function runNspdTask(taskId: string): Promise<NspdTask> {
  const response = await fetch(`${PREFIX}/tasks/${encodeURIComponent(taskId)}/run`, {
    method: "POST",
  })
  if (!response.ok) {
    throw new Error(await readErrorMessage(response))
  }
  return (await response.json()) as NspdTask
}

export async function stopNspdTask(taskId: string): Promise<NspdTask> {
  const response = await fetch(`${PREFIX}/tasks/${encodeURIComponent(taskId)}/stop`, {
    method: "POST",
  })
  if (!response.ok) {
    throw new Error(await readErrorMessage(response))
  }
  return (await response.json()) as NspdTask
}

export async function repeatNspdTask(taskId: string): Promise<NspdTask> {
  const response = await fetch(`${PREFIX}/tasks/${encodeURIComponent(taskId)}/repeat`, {
    method: "POST",
  })
  if (!response.ok) {
    throw new Error(await readErrorMessage(response))
  }
  return (await response.json()) as NspdTask
}

export async function deleteNspdTask(taskId: string): Promise<void> {
  const response = await fetch(`${PREFIX}/tasks/${encodeURIComponent(taskId)}`, {
    method: "DELETE",
  })
  if (!response.ok && response.status !== 204) {
    throw new Error(await readErrorMessage(response))
  }
}

export async function getNspdApiBalance(): Promise<{ balance: number | null }> {
  const response = await fetch(`${PREFIX}/tasks/api-balance`, { cache: "no-store" })
  if (!response.ok) {
    throw new Error(await readErrorMessage(response))
  }
  return (await response.json()) as { balance: number | null }
}

export function nspdTaskResultDownloadHref(taskId: string): string {
  return `${PREFIX}/tasks/${encodeURIComponent(taskId)}/result-file`
}

/** Полный экспорт прогона (метаданные + таблица результата + ошибки + журнал). */
export function nspdTaskExportDownloadHref(taskId: string): string {
  return `${PREFIX}/tasks/${encodeURIComponent(taskId)}/export-file`
}

export function nspdTaskSourceDownloadHref(taskId: string, sourceName: string): string {
  const encoded = sourceName
    .split("/")
    .map((segment) => encodeURIComponent(segment))
    .join("/")
  return `${PREFIX}/tasks/${encodeURIComponent(taskId)}/sources/${encoded}`
}
