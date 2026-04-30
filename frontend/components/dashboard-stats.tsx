"use client"

import * as React from "react"

import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { listPlatformFreshness, listRuns, listSchedulerJobs } from "@/lib/tenders-admin-api"
import type { ParseRunRow, PlatformFreshnessRow, SchedulerJobRow } from "@/lib/tenders-types"
import { listNspdTasks } from "@/lib/nspd-tasks-api"
import type { NspdTask, NspdTaskStatus } from "@/lib/nspd-task-types"
import { parseRunStatusLabelRu } from "@/components/tenders/tender-run-status-badge"
import { cn } from "@/lib/utils"
import { useTendersParseState } from "@/hooks/use-tenders-parse-state"

function formatMsk(iso: string | null): string {
  if (!iso) return "—"
  try {
    const normalized = /([zZ]|[+-]\d{2}:\d{2})$/.test(iso) ? iso : `${iso}Z`
    return new Date(normalized).toLocaleString("ru-RU", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZone: "Europe/Moscow",
    })
  } catch {
    return iso
  }
}

function formatIntervalSeconds(sec: number): string {
  if (sec <= 0) return String(sec)
  if (sec % 86400 === 0) return `каждые ${sec / 86400} дн.`
  if (sec % 3600 === 0) return `каждые ${sec / 3600} ч`
  if (sec % 60 === 0) return `каждые ${sec / 60} мин`
  return `каждые ${sec} с`
}

const NSPD_STATUS_LABEL: Record<NspdTaskStatus, string> = {
  pending: "В очереди",
  processing: "В работе",
  completed: "Завершено",
  warning: "С предупреждением",
  failed: "Ошибка",
  stopped: "Остановлено",
}

function aggregateNspdStatus(tasks: NspdTask[]): Record<NspdTaskStatus, number> {
  const init = {
    pending: 0,
    processing: 0,
    completed: 0,
    warning: 0,
    failed: 0,
    stopped: 0,
  }
  for (const t of tasks) {
    init[t.status] += 1
  }
  return init
}

function aggregateRunStatus(runs: ParseRunRow[]): Record<string, number> {
  const map: Record<string, number> = {}
  for (const r of runs) {
    const k = r.status || "unknown"
    map[k] = (map[k] ?? 0) + 1
  }
  return map
}

function hasDefinedSchedule(job: SchedulerJobRow): boolean {
  if (!job.enabled) return false
  if (job.trigger_type === "cron") {
    return Boolean(job.cron_expr?.trim())
  }
  if (job.trigger_type === "interval") {
    return job.interval_seconds != null && job.interval_seconds > 0
  }
  return false
}

function scheduleLabel(job: SchedulerJobRow): string {
  if (job.trigger_type === "cron" && job.cron_expr?.trim()) {
    return job.cron_expr.trim()
  }
  if (job.trigger_type === "interval" && job.interval_seconds != null && job.interval_seconds > 0) {
    return formatIntervalSeconds(job.interval_seconds)
  }
  return "—"
}

export function DashboardStats() {
  const { state: liveState, error: liveParseError } = useTendersParseState()

  const [ready, setReady] = React.useState(false)
  const [nspdTasks, setNspdTasks] = React.useState<NspdTask[] | null>(null)
  const [runs, setRuns] = React.useState<ParseRunRow[] | null>(null)
  const [schedulerJobs, setSchedulerJobs] = React.useState<SchedulerJobRow[] | null>(null)
  const [platformFreshness, setPlatformFreshness] = React.useState<PlatformFreshnessRow[] | null>(null)

  const [errs, setErrs] = React.useState<{
    nspd?: string
    tenders?: string
    scheduler?: string
    platformFreshness?: string
  }>({})

  const loadHeavy = React.useCallback(async () => {
    const [nspdR, runsR, jobsR, freshnessR] = await Promise.allSettled([
      listNspdTasks(),
      listRuns(200),
      listSchedulerJobs(),
      listPlatformFreshness(24, 48, true),
    ])

    if (nspdR.status === "fulfilled") {
      setNspdTasks(nspdR.value)
    } else {
      setNspdTasks(null)
    }

    if (runsR.status === "fulfilled") {
      setRuns(runsR.value)
    } else {
      setRuns(null)
    }

    if (jobsR.status === "fulfilled") {
      const scheduled = jobsR.value
        .filter(hasDefinedSchedule)
        .slice()
        .sort((a, b) => {
          const ta = a.next_run_at ? new Date(a.next_run_at).getTime() : Number.POSITIVE_INFINITY
          const tb = b.next_run_at ? new Date(b.next_run_at).getTime() : Number.POSITIVE_INFINITY
          return ta - tb
        })
      setSchedulerJobs(scheduled)
    } else {
      setSchedulerJobs(null)
    }

    if (freshnessR.status === "fulfilled") {
      setPlatformFreshness(freshnessR.value)
    } else {
      setPlatformFreshness(null)
    }

    setErrs((prev) => {
      const next = { ...prev }
      if (nspdR.status === "fulfilled") {
        delete next.nspd
      } else {
        next.nspd =
          nspdR.reason instanceof Error ? nspdR.reason.message : String(nspdR.reason)
      }
      if (runsR.status === "fulfilled") {
        delete next.tenders
      } else {
        next.tenders =
          runsR.reason instanceof Error ? runsR.reason.message : String(runsR.reason)
      }
      if (jobsR.status === "fulfilled") {
        delete next.scheduler
      } else {
        next.scheduler =
          jobsR.reason instanceof Error ? jobsR.reason.message : String(jobsR.reason)
      }
      if (freshnessR.status === "fulfilled") {
        delete next.platformFreshness
      } else {
        next.platformFreshness =
          freshnessR.reason instanceof Error ? freshnessR.reason.message : String(freshnessR.reason)
      }
      return next
    })

    setReady(true)
  }, [])

  React.useEffect(() => {
    void loadHeavy()
  }, [loadHeavy])

  const parsing = Boolean(liveState?.parsing)
  const activeRunId = liveState?.active_run_id ?? liveState?.run?.id ?? null

  const nspdByStatus = nspdTasks ? aggregateNspdStatus(nspdTasks) : null
  const nspdActive =
    nspdTasks?.filter((t) => t.status === "processing" || t.status === "pending").length ?? null

  const runsByStatus = runs ? aggregateRunStatus(runs) : null
  const platformIssues = React.useMemo(
    () => (platformFreshness ?? []).filter((p) => p.status === "warning" || p.status === "error" || p.status === "unknown"),
    [platformFreshness],
  )
  const platformErrorCount = platformIssues.filter((p) => p.status === "error").length

  const muted = !ready ? "text-muted-foreground/80" : ""

  return (
    <div className="mx-auto flex min-w-0 w-full max-w-[1640px] flex-col gap-3 overflow-x-hidden">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Card size="sm" className="border-border/60 bg-card/70 shadow-none">
          <CardHeader className="gap-1 pb-0">
            <CardDescription className="text-xs">Парсинг тендеров</CardDescription>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={parsing ? "default" : "secondary"} className="font-normal">
                {parsing ? "Активен" : "Нет"}
              </Badge>
              {parsing && activeRunId != null ? (
                <span className="font-mono text-xs text-muted-foreground">#{activeRunId}</span>
              ) : null}
            </div>
          </CardHeader>
        </Card>
        <Card size="sm" className="border-border/60 bg-card/70 shadow-none">
          <CardHeader className="gap-1 pb-0">
            <CardDescription className="text-xs">NSPD в очереди / работе</CardDescription>
            <CardTitle
              className={cn(
                "font-heading text-3xl leading-none tabular-nums",
                ready && nspdActive !== null && nspdActive > 0 && "text-foreground",
                muted,
              )}
            >
              {ready && nspdActive !== null ? nspdActive : "—"}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card size="sm" className="border-border/60 bg-card/70 shadow-none">
          <CardHeader className="gap-1 pb-0">
            <CardDescription className="text-xs">Всего задач NSPD</CardDescription>
            <CardTitle className={cn("font-heading text-3xl leading-none tabular-nums", muted)}>
              {ready && nspdTasks ? nspdTasks.length : "—"}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card size="sm" className="border-border/60 bg-card/70 shadow-none">
          <CardHeader className="gap-1 pb-0">
            <CardDescription className="text-xs">Прогонов в выборке</CardDescription>
            <CardTitle className={cn("font-heading text-3xl leading-none tabular-nums", muted)}>
              {ready && runs ? runs.length : "—"}
            </CardTitle>
          </CardHeader>
        </Card>
      </div>

      {(liveParseError || errs.nspd || errs.tenders || errs.scheduler || errs.platformFreshness) && (
        <div className="rounded-2xl border border-destructive/30 bg-destructive/5 px-4 py-3 text-xs text-destructive">
          {[liveParseError && `Тендеры (состояние): ${liveParseError}`, errs.nspd, errs.tenders, errs.scheduler, errs.platformFreshness]
            .filter(Boolean)
            .join(" · ")}
        </div>
      )}

      <div className="grid min-w-0 items-start gap-3 lg:grid-cols-2">
        <Card className="min-w-0 border-border/60 shadow-none">
          <CardHeader className="gap-2 space-y-0">
            <CardTitle className="font-heading text-base">NSPD</CardTitle>
            <CardDescription>Сводка по задачам реестра</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 pt-0">
            <div className="overflow-hidden rounded-2xl border border-border/60 bg-card/40">
              {ready && nspdByStatus ? (
                <ul className="divide-y divide-border/80">
                  {(Object.entries(NSPD_STATUS_LABEL) as [NspdTaskStatus, string][]).map(([key, label]) => (
                    <li
                      key={key}
                      className="flex justify-between gap-4 px-4 py-2.5 text-sm first:pt-3 last:pb-3"
                    >
                      <span className="text-muted-foreground">{label}</span>
                      <span className="tabular-nums">{nspdByStatus[key]}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <div className="px-4 py-8 text-center text-sm text-muted-foreground">Загрузка…</div>
              )}
            </div>
          </CardContent>
        </Card>

        <Card className="min-w-0 border-border/60 shadow-none">
          <CardHeader className="gap-2 space-y-0">
            <CardTitle className="font-heading text-base">Тендеры</CardTitle>
            <CardDescription>Последние прогоны (до 200 записей)</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 pt-0">
            <div className="overflow-hidden rounded-2xl border border-border/60 bg-card/40">
              {ready && runsByStatus && runs ? (
                <ul className="divide-y divide-border/80">
                  {Object.entries(runsByStatus)
                    .sort(([a], [b]) =>
                      parseRunStatusLabelRu(a).localeCompare(parseRunStatusLabelRu(b), "ru"),
                    )
                    .map(([status, count]) => (
                      <li
                        key={status}
                        className="flex justify-between gap-4 px-4 py-2.5 text-sm first:pt-3 last:pb-3"
                      >
                        <span className="text-muted-foreground">{parseRunStatusLabelRu(status)}</span>
                        <span className="tabular-nums">{count}</span>
                      </li>
                    ))}
                </ul>
              ) : (
                <div className="px-4 py-8 text-center text-sm text-muted-foreground">Загрузка…</div>
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      <Card className="border-border/60 shadow-none">
        <CardHeader className="gap-2 space-y-0">
          <CardTitle className="font-heading text-base">Состояние площадок</CardTitle>
          <CardDescription>Предупреждения и ошибки, если сбор не был успешным 24/48 часов</CardDescription>
        </CardHeader>
        <CardContent className="pt-0">
          <div className="mb-3 flex items-center gap-2 text-sm">
            <Badge variant={platformErrorCount > 0 ? "destructive" : "secondary"} className="font-normal">
              Ошибок: {platformErrorCount}
            </Badge>
            <Badge variant={platformIssues.length > 0 ? "outline" : "secondary"} className="font-normal">
              Всего проблем: {platformIssues.length}
            </Badge>
          </div>
          <div className="overflow-hidden rounded-2xl border border-border/60 bg-card/40">
            {ready && platformFreshness !== null ? (
              platformIssues.length > 0 ? (
                <ul className="divide-y divide-border/80">
                  {platformIssues.map((item) => (
                    <li
                      key={item.code}
                      className="flex flex-col gap-1 px-4 py-3 text-sm first:pt-4 last:pb-4 sm:flex-row sm:items-start sm:justify-between sm:gap-4"
                    >
                      <div className="min-w-0">
                        <div className="font-medium">{item.display_name}</div>
                        <div className="text-muted-foreground">
                          {item.message}
                          {item.age_hours != null ? ` · отставание ${item.age_hours} ч` : ""}
                        </div>
                      </div>
                      <div className="shrink-0 sm:text-right">
                        <Badge variant={item.status === "error" ? "destructive" : "outline"} className="font-normal">
                          {item.status === "error" ? "Ошибка" : "Предупреждение"}
                        </Badge>
                        <div className="mt-1 text-xs text-muted-foreground">
                          Последний успех: {formatMsk(item.last_success_at)}
                        </div>
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <div className="px-4 py-8 text-center text-muted-foreground">
                  По площадкам нет предупреждений или ошибок.
                </div>
              )
            ) : (
              <div className="px-4 py-8 text-center text-sm text-muted-foreground">Загрузка…</div>
            )}
          </div>
        </CardContent>
      </Card>

      <Card className="border-border/60 shadow-none">
        <CardHeader className="gap-2 space-y-0">
          <CardTitle className="font-heading text-base">Планировщик</CardTitle>
          <CardDescription>Включённые задания с расписанием (cron или интервал) и следующий запуск</CardDescription>
        </CardHeader>
        <CardContent className="pt-0">
          <div className="overflow-hidden rounded-2xl border border-border/60 bg-card/40">
            {ready && schedulerJobs !== null ? (
              schedulerJobs.length > 0 ? (
                <ul className="divide-y divide-border/80">
                  {schedulerJobs.map((job) => (
                    <li
                      key={job.id}
                      className="flex flex-col gap-1 px-4 py-3 text-sm first:pt-4 last:pb-4 sm:flex-row sm:items-start sm:justify-between sm:gap-4"
                    >
                      <div className="min-w-0">
                        <div className="font-medium">{job.name}</div>
                        <div className="text-muted-foreground">
                          {job.trigger_type === "cron" ? "cron" : "интервал"} · {scheduleLabel(job)}
                          {job.timezone ? ` · ${job.timezone}` : ""}
                        </div>
                      </div>
                      <div className="shrink-0 sm:text-right">
                        <div className="text-xs text-muted-foreground">Следующий запуск</div>
                        <div className="tabular-nums">{formatMsk(job.next_run_at)}</div>
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <div className="px-4 py-8 text-center text-muted-foreground">
                  Нет включённых заданий с расписанием.
                </div>
              )
            ) : (
              <div className="px-4 py-8 text-center text-sm text-muted-foreground">Загрузка…</div>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
