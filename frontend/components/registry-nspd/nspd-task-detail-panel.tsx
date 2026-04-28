"use client"

import * as React from "react"
import {
  ArrowReloadHorizontalIcon,
  Delete02Icon,
  Download01Icon,
  Loading03Icon,
  PauseCircleIcon,
  PlayCircleIcon,
  RepeatIcon,
} from "@hugeicons/core-free-icons"
import { HugeiconsIcon } from "@hugeicons/react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Separator } from "@/components/ui/separator"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import {
  nspdPreviewAssetSrc,
  nspdTaskExportDownloadHref,
  nspdTaskResultDownloadHref,
  nspdTaskSourceDownloadHref,
} from "@/lib/nspd-tasks-api"
import type { NspdTask, NspdTaskLogEntry, NspdTaskStage } from "@/lib/nspd-task-types"
import { cn } from "@/lib/utils"

import { NspdStatusBadge } from "@/components/registry-nspd/nspd-status-badge"

const STAGE_LABELS: Record<NspdTaskStage, string> = {
  queued: "В очереди",
  parsing: "Разбор входа",
  api_lookup: "Запросы к API",
  map_generation: "Карты",
  excel_build: "Сборка отчёта",
  done: "Готово",
  error: "Ошибка",
  stopped: "Остановлено",
}

function previewLooksLikeRasterImage(url: string): boolean {
  const path = url.split("?")[0]?.toLowerCase() ?? ""
  return /\.(png|jpe?g|gif|webp)$/i.test(path) || path.includes("/maps/")
}

function formatWhen(value: string): string {
  if (!value.includes("T")) return value
  return new Intl.DateTimeFormat("ru-RU", {
    timeZone: "Europe/Moscow",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(new Date(value))
}

function ResultPreviewCell({
  cell,
  columnTitle,
}: {
  cell: string
  columnTitle: string
}) {
  const raw = cell.trim()
  const assetSrc = nspdPreviewAssetSrc(raw)
  const tryImage =
    assetSrc &&
    (columnTitle === "Карта" || previewLooksLikeRasterImage(assetSrc) || previewLooksLikeRasterImage(raw))

  const [imgOk, setImgOk] = React.useState(true)

  React.useEffect(() => {
    setImgOk(true)
  }, [assetSrc, tryImage])

  if (tryImage && assetSrc && imgOk) {
    return (
      <div className="flex min-w-[120px] max-w-[min(320px,42vw)] flex-col gap-1 py-0.5">
        {/* eslint-disable-next-line @next/next/no-img-element -- динамические URL превью с бэка / S3 */}
        <img
          src={assetSrc}
          alt=""
          className="max-h-40 w-auto rounded-lg border border-border/80 bg-muted/20 object-contain"
          loading="lazy"
          onError={() => setImgOk(false)}
        />
        {raw !== assetSrc ? (
          <span className="break-all text-[10px] text-muted-foreground">{raw}</span>
        ) : null}
      </div>
    )
  }

  if (tryImage && assetSrc && !imgOk) {
    return (
      <a
        href={assetSrc}
        target="_blank"
        rel="noreferrer"
        className="break-all text-xs text-primary underline-offset-2 hover:underline"
      >
        {raw || "Открыть файл"}
      </a>
    )
  }

  return <span className="break-words text-xs">{cell}</span>
}

function logTone(entry: NspdTaskLogEntry): string {
  if (entry.level === "error") return "text-destructive"
  if (entry.level === "warning") return "text-amber-700 dark:text-amber-400"
  return "text-muted-foreground"
}

export type NspdTaskDetailPanelProps = {
  task: NspdTask
  isRefreshing?: boolean
  pending?: "run" | "stop" | "repeat" | null
  onRefresh: () => void
  onRun: () => void
  onStop: () => void
  onRepeat: () => void
  onDeleteClick: () => void
}

export function NspdTaskDetailPanel({
  task,
  isRefreshing,
  pending,
  onRefresh,
  onRun,
  onStop,
  onRepeat,
  onDeleteClick,
}: NspdTaskDetailPanelProps) {
  const logs = [...(task.logs ?? [])].sort((a, b) => a.at.localeCompare(b.at))
  const canRun = task.status === "pending" || task.status === "stopped" || task.status === "failed"
  const canStop = task.status === "processing"
  const canRepeat = task.status === "completed" || task.status === "warning" || task.status === "failed"
  const sourceNames =
    task.sourceFileNames && task.sourceFileNames.length > 0
      ? task.sourceFileNames
      : task.sourceFileName
        ? [task.sourceFileName]
        : []

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4 md:p-6">
        <div className="space-y-2">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0 space-y-1">
              <h2 className="font-heading text-lg font-medium leading-tight break-words">{task.title}</h2>
              <p className="font-mono text-xs text-muted-foreground">{task.id}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <NspdStatusBadge status={task.status} />
              <Badge variant="outline">{STAGE_LABELS[task.stage]}</Badge>
            </div>
          </div>

          <div className="space-y-1.5">
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>Прогресс</span>
              <span>{task.progress}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
              <div
                className="h-full rounded-full bg-primary transition-[width] duration-300"
                style={{ width: `${Math.min(100, Math.max(0, task.progress))}%` }}
              />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2 text-center text-xs">
            <div className="rounded-2xl border border-border/60 bg-muted/30 px-2 py-2">
              <div className="text-muted-foreground">Обработано</div>
              <div className="text-base font-medium tabular-nums">{task.processedCount}</div>
            </div>
            <div className="rounded-2xl border border-border/60 bg-muted/30 px-2 py-2">
              <div className="text-muted-foreground">Успешно</div>
              <div className="text-base font-medium tabular-nums text-emerald-700 dark:text-emerald-400">
                {task.successfulCount}
              </div>
            </div>
            <div className="rounded-2xl border border-border/60 bg-muted/30 px-2 py-2">
              <div className="text-muted-foreground">Ошибки</div>
              <div className="text-base font-medium tabular-nums text-destructive">{task.failedCount}</div>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
          <span>
            Создана: <span className="text-foreground">{formatWhen(task.createdAt)}</span>
          </span>
          <span>
            Обновлена: <span className="text-foreground">{formatWhen(task.updatedAt)}</span>
          </span>
          {task.createdBy ? (
            <span>
              Автор: <span className="text-foreground">{task.createdBy}</span>
            </span>
          ) : null}
        </div>

        {task.hasPartialResult ? (
          <p className="rounded-2xl border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-900 dark:text-amber-100">
            Есть частичный результат: отчёт может содержать неполные данные.
          </p>
        ) : null}

        <Separator />

        <Tabs defaultValue="overview" className="w-full gap-3">
          <TabsList className="h-auto w-full flex-wrap justify-start gap-1 rounded-2xl p-1">
            <TabsTrigger value="overview" className="rounded-xl px-3 py-1.5 text-xs">
              Обзор
            </TabsTrigger>
            <TabsTrigger value="logs" className="rounded-xl px-3 py-1.5 text-xs">
              Журнал
              {logs.length > 0 ? (
                <span className="ms-1 rounded-full bg-muted px-1.5 py-0 text-[10px]">{logs.length}</span>
              ) : null}
            </TabsTrigger>
            <TabsTrigger value="errors" className="rounded-xl px-3 py-1.5 text-xs">
              Ошибки
              {task.errors.length > 0 ? (
                <span className="ms-1 rounded-full bg-destructive/15 px-1.5 py-0 text-[10px] text-destructive">
                  {task.errors.length}
                </span>
              ) : null}
            </TabsTrigger>
            <TabsTrigger value="preview" className="rounded-xl px-3 py-1.5 text-xs">
              Превью
            </TabsTrigger>
          </TabsList>

          <TabsContent value="overview" className="mt-0 space-y-4">
            <div className="space-y-2 text-sm">
              <div>
                <span className="text-muted-foreground">Источник: </span>
                <span>{task.source === "file" ? "Файл" : "Текст"}</span>
              </div>
              {sourceNames.length > 0 ? (
                <div className="space-y-1">
                  <p className="text-xs text-muted-foreground">Исходные файлы</p>
                  <ul className="space-y-1">
                    {sourceNames.map((name) => (
                      <li key={name}>
                        <a
                          href={nspdTaskSourceDownloadHref(task.id, name)}
                          className="text-primary underline-offset-4 hover:underline"
                          target="_blank"
                          rel="noreferrer"
                        >
                          {name}
                        </a>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {task.source === "text" && task.sourceText ? (
                <div className="space-y-1">
                  <p className="text-xs text-muted-foreground">Текст запроса</p>
                  <pre className="max-h-40 overflow-auto rounded-2xl border bg-muted/20 p-3 text-xs whitespace-pre-wrap">
                    {task.sourceText}
                  </pre>
                </div>
              ) : null}
            </div>

            <div className="space-y-2">
              <p className="text-xs font-medium text-muted-foreground">
                Кадастровые номера ({task.cadastralNumbers.length})
              </p>
              <div className="flex max-h-48 flex-wrap gap-1.5 overflow-y-auto rounded-2xl border bg-muted/15 p-3">
                {task.cadastralNumbers.map((cn) => (
                  <span
                    key={cn}
                    className="rounded-full border border-border/80 bg-background px-2 py-0.5 font-mono text-[11px]"
                  >
                    {cn}
                  </span>
                ))}
              </div>
            </div>

            {task.reportName ? (
              <div className="flex flex-wrap items-center gap-2">
                <a
                  href={nspdTaskResultDownloadHref(task.id)}
                  className="inline-flex items-center gap-2 rounded-full border border-primary/40 bg-primary/10 px-4 py-2 text-sm font-medium text-primary hover:bg-primary/15"
                  target="_blank"
                  rel="noreferrer"
                >
                  <HugeiconsIcon icon={Download01Icon} strokeWidth={2} className="size-4" />
                  Скачать {task.reportName}
                </a>
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">Отчёт появится после завершения этапа сборки.</p>
            )}
          </TabsContent>

          <TabsContent value="logs" className="mt-0">
            {logs.length === 0 ? (
              <p className="text-sm text-muted-foreground">Событий пока нет.</p>
            ) : (
              <ul className="max-h-[min(420px,50vh)] space-y-2 overflow-y-auto pe-1 text-xs">
                {logs.map((entry, idx) => (
                  <li
                    key={`${entry.at}-${idx}`}
                    className={cn("rounded-2xl border border-border/50 bg-muted/10 px-3 py-2", logTone(entry))}
                  >
                    <div className="flex flex-wrap justify-between gap-1 text-[10px] uppercase tracking-wide opacity-80">
                      <span>{formatWhen(entry.at)}</span>
                      {entry.stage ? <span>{STAGE_LABELS[entry.stage]}</span> : null}
                    </div>
                    <p className="mt-1 break-words text-foreground">{entry.message}</p>
                    {entry.cadastralNumber ? (
                      <p className="mt-1 font-mono text-[11px] text-muted-foreground">{entry.cadastralNumber}</p>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </TabsContent>

          <TabsContent value="errors" className="mt-0">
            {task.errors.length === 0 ? (
              <p className="text-sm text-muted-foreground">Ошибок по объектам нет.</p>
            ) : (
              <ul className="max-h-[min(420px,50vh)] space-y-2 overflow-y-auto pe-1 text-xs">
                {task.errors.map((err, idx) => (
                  <li key={`${err.cadastralNumber}-${idx}`} className="rounded-2xl border border-destructive/30 bg-destructive/5 px-3 py-2">
                    <p className="font-mono text-[11px] text-destructive">{err.cadastralNumber}</p>
                    <p className="mt-1 text-foreground">{err.message}</p>
                  </li>
                ))}
              </ul>
            )}
          </TabsContent>

          <TabsContent value="preview" className="mt-0 space-y-3">
            {!task.resultPreview?.sheets?.length ? (
              <p className="text-sm text-muted-foreground">Превью результата появится после обработки данных.</p>
            ) : (
              task.resultPreview.sheets.map((sheet) => {
                const headerRow = sheet.rows[0] ?? []
                return (
                <div key={sheet.name} className="space-y-2">
                  <p className="text-xs font-medium text-muted-foreground">{sheet.name}</p>
                  <div className="overflow-x-auto rounded-2xl border">
                    <Table className="min-w-full table-auto">
                      <TableHeader>
                        <TableRow>
                          {headerRow.map((cell, i) => (
                            <TableHead key={i} className="max-w-[320px] whitespace-normal align-top text-xs leading-snug">
                              {cell}
                            </TableHead>
                          ))}
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {sheet.rows.slice(1, 26).map((row, ri) => (
                          <TableRow key={ri}>
                            {row.map((cell, ci) => (
                              <TableCell
                                key={ci}
                                className="max-w-[320px] whitespace-normal align-top text-xs leading-snug break-words [&:has(img)]:max-w-none"
                              >
                                <ResultPreviewCell cell={cell} columnTitle={headerRow[ci] ?? ""} />
                              </TableCell>
                            ))}
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                  {sheet.rows.length > 26 ? (
                    <p className="text-[11px] text-muted-foreground">Показаны первые 25 строк данных.</p>
                  ) : null}
                </div>
                )
              })
            )}
          </TabsContent>
        </Tabs>
      </div>

      <div className="border-t bg-muted/10 p-4">
        <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" asChild>
              <a
                href={nspdTaskExportDownloadHref(task.id)}
                target="_blank"
                rel="noreferrer"
                download
                className="inline-flex items-center gap-1"
              >
                <HugeiconsIcon icon={Download01Icon} strokeWidth={2} className="size-4" />
                Экспорт Excel
              </a>
            </Button>
            <Button type="button" variant="outline" size="sm" onClick={() => onRefresh()} disabled={isRefreshing}>
              {isRefreshing ? (
                <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-4 animate-spin" />
              ) : (
                <HugeiconsIcon icon={ArrowReloadHorizontalIcon} strokeWidth={2} className="size-4" />
              )}
              Обновить
            </Button>
            {canRun ? (
              <Button type="button" size="sm" onClick={() => onRun()} disabled={pending !== null}>
                {pending === "run" ? (
                  <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-4 animate-spin" />
                ) : (
                  <HugeiconsIcon icon={PlayCircleIcon} strokeWidth={2} className="size-4" />
                )}
                Запуск
              </Button>
            ) : null}
            {canStop ? (
              <Button type="button" variant="secondary" size="sm" onClick={() => onStop()} disabled={pending !== null}>
                {pending === "stop" ? (
                  <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-4 animate-spin" />
                ) : (
                  <HugeiconsIcon icon={PauseCircleIcon} strokeWidth={2} className="size-4" />
                )}
                Стоп
              </Button>
            ) : null}
            {canRepeat ? (
              <Button type="button" variant="outline" size="sm" onClick={() => onRepeat()} disabled={pending !== null}>
                {pending === "repeat" ? (
                  <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-4 animate-spin" />
                ) : (
                  <HugeiconsIcon icon={RepeatIcon} strokeWidth={2} className="size-4" />
                )}
                Повторить
              </Button>
            ) : null}
          </div>
          <Button type="button" variant="ghost" size="sm" className="text-destructive hover:text-destructive" onClick={onDeleteClick}>
            <HugeiconsIcon icon={Delete02Icon} strokeWidth={2} className="size-4" />
            Удалить
          </Button>
        </div>
      </div>
    </div>
  )
}
