"use client"

import * as React from "react"
import Link from "next/link"
import { toast } from "sonner"
import {
  type ColumnDef,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  type SortingState,
  useReactTable,
} from "@tanstack/react-table"

import { useTendersParseState } from "@/hooks/use-tenders-parse-state"
import { useTendersWebSocket } from "@/hooks/use-tenders-ws"
import {
  listRuns,
  triggerRun,
  deleteRun,
} from "@/lib/tenders-admin-api"
import type { ParseRunRow } from "@/lib/tenders-types"
import { cn } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"
import {
  Drawer,
  DrawerContent,
  DrawerDescription,
  DrawerFooter,
  DrawerHeader,
  DrawerTitle,
} from "@/components/ui/drawer"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { HugeiconsIcon } from "@hugeicons/react"
import {
  ArrowReloadHorizontalIcon,
  Delete02Icon,
  Download01Icon,
  MoreVerticalIcon,
  RepeatIcon,
  Settings02Icon,
  WifiConnected01Icon,
  CloudServerIcon,
  Loading03Icon,
} from "@hugeicons/core-free-icons"
import { TenderSchedulerCard } from "@/components/tenders/tender-scheduler-card"
import { TenderRunDetailPanel } from "@/components/tenders/tender-run-detail-panel"
import { TenderTasksManager } from "@/components/tenders/tender-tasks-manager"
import { TenderRunStatusBadge } from "@/components/tenders/tender-run-status-badge"
import { useIsMobile } from "@/hooks/use-mobile"
import { getRunExportDownloadHref } from "@/lib/tenders-admin-api"

function formatDt(iso: string | null | undefined) {
  if (!iso) {
    return "—"
  }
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

export function TendersAdminWorkspace() {
  const isMobile = useIsMobile()
  const { state: liveState, error: liveError, refresh, connectionLabel } = useTendersParseState()
  const [runs, setRuns] = React.useState<ParseRunRow[]>([])
  const [runsLoading, setRunsLoading] = React.useState(true)
  const [refreshing, setRefreshing] = React.useState(false)
  const [openRunId, setOpenRunId] = React.useState<number | null>(null)
  const [detailReloadNonce, setDetailReloadNonce] = React.useState(0)
  const [schedulerReloadNonce, setSchedulerReloadNonce] = React.useState(0)
  const [actionPending, setActionPending] = React.useState<{ runId: number; kind: "repeat" | "delete" } | null>(null)
  const [deleteConfirmId, setDeleteConfirmId] = React.useState<number | null>(null)

  const loadRuns = React.useCallback(async () => {
    setRunsLoading(true)
    try {
      setRuns(await listRuns(50))
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Не удалось загрузить прогоны")
    } finally {
      setRunsLoading(false)
    }
  }, [])

  React.useEffect(() => {
    void loadRuns()
  }, [loadRuns])

  React.useEffect(() => {
    const r = liveState?.run
    if (r?.status === "success" || r?.status === "failed") {
      void loadRuns()
    }
  }, [liveState?.run?.status, liveState?.run?.finished_at, loadRuns])

  // WebSocket с автоматическим переподключением для обновления списка прогонов
  const handleWsMessage = React.useCallback((data: any) => {
    // Обновить список при изменении прогона
    if (data.type === "run_update") {
      void loadRuns()
    }
  }, [loadRuns])

  useTendersWebSocket(handleWsMessage)

  const onManualRefresh = async () => {
    setRefreshing(true)
    try {
      await Promise.all([refresh(), loadRuns()])
      setSchedulerReloadNonce((n) => n + 1)
      setDetailReloadNonce((n) => n + 1)
      toast.success("Данные обновлены")
    } catch {
      toast.message("Часть запросов не удалась", { description: "Проверьте консоль и ключ API" })
    } finally {
      setRefreshing(false)
    }
  }

  const handleRepeat = React.useCallback(async (runId: number) => {
    setActionPending({ runId, kind: "repeat" })
    try {
      const out = await triggerRun(false, null)
      toast.success(`Запущен повторный прогон #${out.run_id}`)
      await loadRuns()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Не удалось повторить")
    } finally {
      setActionPending(null)
    }
  }, [loadRuns])

  const handleDelete = React.useCallback(async (runId: number) => {
    setActionPending({ runId, kind: "delete" })
    try {
      await deleteRun(runId)
      toast.success("Прогон удалён")
      setOpenRunId((prev) => (prev === runId ? null : prev))
      await loadRuns()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Не удалось удалить")
    } finally {
      setActionPending(null)
      setDeleteConfirmId(null)
    }
  }, [loadRuns])

  const selectedRun = React.useMemo(
    () => (openRunId ? runs.find((run) => run.id === openRunId) ?? null : null),
    [openRunId, runs]
  )

  const metrics = React.useMemo(() => {
    const active = runs.filter((r) => r.status === "running" || r.status === "queued").length
    const done = runs.filter((r) => r.status === "success").length
    const issues = runs.filter((r) => r.status === "failed").length
    return { total: runs.length, active, done, issues }
  }, [runs])

  const parsing = Boolean(liveState?.parsing)

  const [sorting, setSorting] = React.useState<SortingState>([{ id: "id", desc: true }])

  const columns = React.useMemo<ColumnDef<ParseRunRow>[]>(
    () => [
      {
        accessorKey: "id",
        header: "#",
        cell: ({ row }) => <span className="font-mono text-xs">{row.original.id}</span>,
      },
      {
        accessorKey: "task_id",
        header: "Задача",
        cell: ({ row }) => (
          <span className="text-xs text-muted-foreground">
            {row.original.task_id ? `#${row.original.task_id}` : "—"}
          </span>
        ),
      },
      {
        accessorKey: "status",
        header: "Статус",
        cell: ({ row }) => <TenderRunStatusBadge status={row.original.status} />,
      },
      {
        accessorKey: "total_found",
        header: "Найдено",
        cell: ({ row }) => (
          <span className="tabular-nums">{row.original.total_found}</span>
        ),
      },
      {
        accessorKey: "total_filtered",
        header: "Отбор",
        cell: ({ row }) => (
          <span className="tabular-nums">{row.original.total_filtered}</span>
        ),
      },
      {
        accessorKey: "started_at",
        header: "Старт",
        cell: ({ row }) => (
          <span className="text-xs text-muted-foreground whitespace-nowrap">
            {formatDt(row.original.started_at)}
          </span>
        ),
      },
      {
        id: "actions",
        header: "",
        enableSorting: false,
        cell: ({ row }) => {
          const run = row.original
          const busy = actionPending?.runId === run.id
          const canRepeat = run.status === "success" || run.status === "failed"
          return (
            <div className="flex justify-end" onClick={(e) => e.stopPropagation()}>
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button type="button" variant="ghost" size="icon-sm" className="text-muted-foreground">
                    <HugeiconsIcon icon={MoreVerticalIcon} strokeWidth={2} className="size-4" />
                    <span className="sr-only">Действия</span>
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="w-48">
                  <DropdownMenuItem
                    onClick={() => {
                      setOpenRunId(run.id)
                    }}
                  >
                    Открыть детали
                  </DropdownMenuItem>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem
                    disabled={busy || !canRepeat}
                    onClick={() => void handleRepeat(run.id)}
                  >
                    Повторить
                  </DropdownMenuItem>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem
                    disabled={busy}
                    className="text-destructive focus:text-destructive"
                    onClick={() => setDeleteConfirmId(run.id)}
                  >
                    Удалить
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          )
        },
      },
    ],
    [actionPending, handleRepeat, handleDelete]
  )

  const table = useReactTable({
    data: runs,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  })

  const connectionBadge =
    connectionLabel === "WebSocket" ? (
      <Badge variant="secondary" className="gap-1 font-normal">
        <HugeiconsIcon icon={WifiConnected01Icon} strokeWidth={2} className="size-3.5" />
        Live
      </Badge>
    ) : connectionLabel === "WS…" ? (
      <Badge variant="outline" className="gap-1 font-normal">
        <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-3.5 animate-spin" />
        Загрузка...
      </Badge>
    ) : connectionLabel === "WS ошибка" ? (
      <Badge variant="destructive" className="gap-1 font-normal">
        <HugeiconsIcon icon={CloudServerIcon} strokeWidth={2} className="size-3.5" />
        Ошибка
      </Badge>
    ) : (
      <Badge variant="outline" className="gap-1 font-normal">
        <HugeiconsIcon icon={CloudServerIcon} strokeWidth={2} className="size-3.5" />
        Нет соединения
      </Badge>
    )

  const detailOpen = Boolean(selectedRun)

  const panelPending =
    selectedRun && actionPending?.runId === selectedRun.id ? actionPending.kind : null

  return (
    <div className="mx-auto flex min-w-0 w-full max-w-[1640px] flex-col gap-3 overflow-x-hidden">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Card size="sm" className="border-border/60 bg-card/70 shadow-none">
          <CardHeader className="gap-1 pb-0">
            <CardDescription className="text-xs">Всего прогонов</CardDescription>
            <CardTitle className="font-heading text-3xl leading-none tabular-nums">{metrics.total}</CardTitle>
          </CardHeader>
        </Card>
        <Card size="sm" className="border-border/60 bg-card/70 shadow-none">
          <CardHeader className="gap-1 pb-0">
            <CardDescription className="text-xs">Активных</CardDescription>
            <CardTitle className="font-heading text-3xl leading-none tabular-nums">{metrics.active}</CardTitle>
          </CardHeader>
        </Card>
        <Card size="sm" className="border-border/60 bg-card/70 shadow-none">
          <CardHeader className="gap-1 pb-0">
            <CardDescription className="text-xs">Успешно</CardDescription>
            <CardTitle className="font-heading text-3xl leading-none tabular-nums text-emerald-700 dark:text-emerald-400">
              {metrics.done}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card size="sm" className="border-border/60 bg-card/70 shadow-none">
          <CardHeader className="gap-1 pb-0">
            <CardDescription className="text-xs">С ошибками</CardDescription>
            <CardTitle className="font-heading text-3xl leading-none tabular-nums text-destructive">{metrics.issues}</CardTitle>
          </CardHeader>
        </Card>
      </div>

      <div className="grid min-w-0 items-start gap-3 xl:grid-cols-12">
        <div className="order-2 min-w-0 space-y-3 xl:order-1 xl:col-span-4">
          <TenderSchedulerCard key={schedulerReloadNonce} onJobCreated={() => void loadRuns()} />
          <TenderTasksManager onTaskRun={() => void loadRuns()} />
        </div>

        <Card className="order-1 min-w-0 border-border/60 xl:order-2 xl:col-span-8">
          <CardHeader className="gap-2 space-y-0">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
              <div className="space-y-1">
                <CardTitle className="font-heading text-base">Прогоны</CardTitle>
                <CardDescription>История выполненных и активных прогонов</CardDescription>
              </div>
              <div className="flex flex-wrap items-center gap-2 lg:justify-end">
                <div className="flex flex-wrap items-center gap-2">
                  {connectionBadge}
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="shrink-0"
                  onClick={() => void onManualRefresh()}
                  disabled={refreshing}
                >
                  <HugeiconsIcon icon={ArrowReloadHorizontalIcon} strokeWidth={2} className="size-4" />
                  {refreshing ? "…" : "Обновить"}
                </Button>
                <Button variant="outline" size="sm" className="gap-1.5 shrink-0" asChild>
                  <Link href="/settings#tenders-service">
                    <HugeiconsIcon icon={Settings02Icon} className="size-4" />
                    Настройки
                  </Link>
                </Button>
              </div>
            </div>
          </CardHeader>
          <CardContent className={cn("flex flex-col", isMobile ? "gap-3 px-3 pb-3" : "min-h-[320px]")}>
            {isMobile ? (
              <div className="space-y-2">
                {runs.length === 0 ? (
                  <div className="rounded-2xl border border-border/60 bg-card/40 px-4 py-8 text-center text-sm text-muted-foreground">
                    {runsLoading ? "Загрузка…" : "Прогонов пока нет"}
                  </div>
                ) : (
                  runs.map((run) => (
                    <div
                      key={run.id}
                      role="button"
                      tabIndex={0}
                      onClick={() => setOpenRunId(run.id)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault()
                          setOpenRunId(run.id)
                        }
                      }}
                      className="space-y-2 rounded-2xl border border-border/60 bg-card/40 p-3"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="font-mono text-sm font-medium">#{run.id}</div>
                        <TenderRunStatusBadge status={run.status} className="shrink-0" />
                      </div>
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                        <span>{run.task_id ? `Задача #${run.task_id}` : run.trigger_type}</span>
                        <span>Найдено: {run.total_found}</span>
                      </div>
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                        <span>Отбор: {run.total_filtered}</span>
                        <span>{formatDt(run.started_at)}</span>
                      </div>
                    </div>
                  ))
                )}
              </div>
            ) : (
              <div className="overflow-hidden rounded-2xl border border-border/60 bg-card/40">
                <Table>
                  <TableHeader>
                    {table.getHeaderGroups().map((headerGroup) => (
                      <TableRow key={headerGroup.id} className="bg-muted/20 hover:bg-muted/20">
                        {headerGroup.headers.map((header) => (
                          <TableHead key={header.id} className="text-xs font-medium">
                            {header.isPlaceholder ? null : header.column.getCanSort() ? (
                              <button
                                type="button"
                                className="inline-flex items-center gap-1 rounded-md px-1 py-0.5 hover:bg-muted/80"
                                onClick={header.column.getToggleSortingHandler()}
                              >
                                {flexRender(header.column.columnDef.header, header.getContext())}
                                {{
                                  asc: " ↑",
                                  desc: " ↓",
                                }[header.column.getIsSorted() as string] ?? null}
                              </button>
                            ) : (
                              flexRender(header.column.columnDef.header, header.getContext())
                            )}
                          </TableHead>
                        ))}
                      </TableRow>
                    ))}
                  </TableHeader>
                  <TableBody>
                    {table.getRowModel().rows.length === 0 ? (
                      <TableRow className="hover:bg-transparent">
                        <TableCell colSpan={columns.length} className="h-24 text-center text-muted-foreground">
                          {runsLoading ? "Загрузка…" : "Прогонов пока нет"}
                        </TableCell>
                      </TableRow>
                    ) : (
                      table.getRowModel().rows.map((row) => {
                        const run = row.original
                        const selected = openRunId === run.id
                        return (
                          <TableRow
                            key={row.id}
                            data-state={selected ? "selected" : undefined}
                            className="cursor-pointer"
                            onClick={() => setOpenRunId(run.id)}
                          >
                            {row.getVisibleCells().map((cell) => (
                              <TableCell key={cell.id} className="align-middle">
                                {flexRender(cell.column.columnDef.cell, cell.getContext())}
                              </TableCell>
                            ))}
                          </TableRow>
                        )
                      })
                    )}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {!isMobile ? (
        <Sheet open={detailOpen} onOpenChange={(open) => !open && setOpenRunId(null)}>
          <SheetContent
            side="right"
            className="!w-[40vw] !max-w-[40vw] min-w-0 gap-0 border-l p-0"
          >
            {selectedRun ? (
              <>
                <SheetHeader className="border-b p-4 text-start sm:p-6">
                  <SheetTitle className="font-heading text-start">Карточка прогона</SheetTitle>
                  <SheetDescription className="text-start">Детали и статистика прогона</SheetDescription>
                </SheetHeader>
                <TenderRunDetailPanel
                  run={selectedRun}
                  reloadNonce={detailReloadNonce}
                  onDelete={() => setDeleteConfirmId(selectedRun.id)}
                />
              </>
            ) : null}
          </SheetContent>
        </Sheet>
      ) : (
        <Drawer open={detailOpen} onOpenChange={(open) => !open && setOpenRunId(null)}>
          <DrawerContent className="flex !h-[min(92dvh,100svh)] min-h-0 max-h-[100svh] flex-col gap-0 overflow-hidden !p-0 !pb-[max(10px,env(safe-area-inset-bottom,0px))]">
            {selectedRun ? (
              <>
                <DrawerHeader className="shrink-0 border-b px-4 pb-3 pt-2 text-start sm:px-5">
                  <DrawerTitle className="text-base leading-tight sm:text-lg">Карточка прогона</DrawerTitle>
                  <DrawerDescription className="text-xs sm:text-sm">
                    Детали и статистика прогона
                  </DrawerDescription>
                </DrawerHeader>
                <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden overscroll-contain px-3 pt-1 pb-[calc(2rem+env(safe-area-inset-bottom,0px))] [-webkit-overflow-scrolling:touch] sm:px-4">
                  <TenderRunDetailPanel
                    run={selectedRun}
                    reloadNonce={detailReloadNonce}
                    onDelete={() => setDeleteConfirmId(selectedRun.id)}
                    showFooterActions={false}
                  />
                </div>
                <DrawerFooter className="shrink-0 border-t bg-background/95 px-3 pt-2 pb-[calc(env(safe-area-inset-bottom,0px)+0.5rem)]">
                  <div className="flex w-full items-center gap-2">
                    <Button variant="outline" size="sm" className="h-9 flex-1" asChild>
                      <a
                        href={getRunExportDownloadHref(selectedRun.id)}
                        target="_blank"
                        rel="noreferrer"
                        download
                        className="inline-flex w-full items-center justify-center gap-1"
                      >
                        <HugeiconsIcon icon={Download01Icon} strokeWidth={2} className="size-4" />
                        Экспорт
                      </a>
                    </Button>
                    <Button
                      type="button"
                      variant="destructive"
                      size="sm"
                      className="h-9 w-9 px-0"
                      onClick={() => setDeleteConfirmId(selectedRun.id)}
                      title="Удалить прогон"
                      aria-label="Удалить прогон"
                    >
                      <HugeiconsIcon icon={Delete02Icon} strokeWidth={2} className="size-4" />
                    </Button>
                  </div>
                </DrawerFooter>
              </>
            ) : null}
          </DrawerContent>
        </Drawer>
      )}

      <AlertDialog open={Boolean(deleteConfirmId)} onOpenChange={(open) => !open && setDeleteConfirmId(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Удалить прогон?</AlertDialogTitle>
            <AlertDialogDescription>
              Это действие необратимо. Прогон #{deleteConfirmId} и все связанные данные (тендеры, логи, статистика) будут удалены.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Отмена</AlertDialogCancel>
            <AlertDialogAction
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
              onClick={() => deleteConfirmId && void handleDelete(deleteConfirmId)}
            >
              Удалить
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
