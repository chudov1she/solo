export type NspdTaskStatus = "pending" | "processing" | "completed" | "warning" | "failed" | "stopped"

export type NspdTaskStage =
  | "queued"
  | "parsing"
  | "api_lookup"
  | "map_generation"
  | "excel_build"
  | "done"
  | "error"
  | "stopped"

export type NspdTaskSource = "text" | "file"

export type NspdTaskError = {
  cadastralNumber: string
  message: string
}

export type NspdTaskLogLevel = "info" | "warning" | "error"

export type NspdTaskLogEntry = {
  at: string
  level: NspdTaskLogLevel
  message: string
  stage?: NspdTaskStage
  cadastralNumber?: string
}

export type NspdTaskResultPreviewSheet = {
  name: string
  rows: string[][]
}

export type NspdTaskResultPreview = {
  sheets: NspdTaskResultPreviewSheet[]
}

export type NspdTask = {
  id: string
  source: NspdTaskSource
  sourceText?: string
  sourceFileName?: string
  sourceFileUrl?: string
  sourceFileNames?: string[]
  sourceFileUrls?: string[]
  status: NspdTaskStatus
  stage: NspdTaskStage
  title: string
  createdBy?: string
  createdAt: string
  updatedAt: string
  cadastralNumbers: string[]
  processedCount: number
  successfulCount: number
  failedCount: number
  progress: number
  reportName?: string
  resultFileUrl?: string
  hasPartialResult?: boolean
  resultPreview?: NspdTaskResultPreview
  errors: NspdTaskError[]
  logs?: NspdTaskLogEntry[]
}

export type NspdTaskSourcePreview = {
  count: number
  numbers: string[]
}

export type NspdRealtimeAuthResponse = {
  token: string
  websocketUrl: string
  socketIo: {
    origin: string
    path: string
    auth: { token: string }
  }
}
