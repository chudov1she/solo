"use client"

import * as React from "react"
import {
  type ColumnDef,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  type SortingState,
  useReactTable,
} from "@tanstack/react-table"
import { io, type Socket } from "socket.io-client"
import { toast } from "sonner"
import {
  Add01Icon,
  ArrowReloadHorizontalIcon,
  CloudServerIcon,
  FolderUploadIcon,
  Loading03Icon,
  MoreVerticalIcon,
  PauseCircleIcon,
  PlayCircleIcon,
  RepeatIcon,
  WifiConnected01Icon,
} from "@hugeicons/core-free-icons"
import { HugeiconsIcon } from "@hugeicons/react"

import { NspdStatusBadge } from "@/components/registry-nspd/nspd-status-badge"
import { NspdTaskDetailPanel } from "@/components/registry-nspd/nspd-task-detail-panel"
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
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Drawer,
  DrawerContent,
  DrawerDescription,
  DrawerHeader,
  DrawerTitle,
} from "@/components/ui/drawer"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { useIsMobile } from "@/hooks/use-mobile"
import {
  createNspdTaskFromFiles,
  createNspdTaskFromText,
  deleteNspdTask,
  getNspdApiBalance,
  getNspdTask,
  listNspdTasks,
  previewNspdTaskFiles,
  previewNspdTaskText,
  repeatNspdTask,
  runNspdTask,
  stopNspdTask,
} from "@/lib/nspd-tasks-api"
import type { NspdRealtimeAuthResponse, NspdTask, NspdTaskStatus } from "@/lib/nspd-task-types"
import { cn } from "@/lib/utils"

type CreateSourceMode = "text" | "file"

type ConnectionMode = "connecting" | "live" | "polling"

type ActionPending = { taskId: string; kind: "run" | "stop" | "repeat" } | null

function formatServerDate(value: string): string {
  if (!value.includes("T")) return value
  return new Intl.DateTimeFormat("ru-RU", {
    timeZone: "Europe/Moscow",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value))
}

export function NspdRegistryWorkspace() {
  const isMobile = useIsMobile()
  const [tasks, setTasks] = React.useState<NspdTask[]>([])
  const [loading, setLoading] = React.useState(true)
  const [query, setQuery] = React.useState("")
  const [openTaskId, setOpenTaskId] = React.useState<string | null>(null)
  const [detailRefreshing, setDetailRefreshing] = React.useState(false)
  const [actionPending, setActionPending] = React.useState<ActionPending>(null)
  const [deleteTargetId, setDeleteTargetId] = React.useState<string | null>(null)
  const [sourceMode, setSourceMode] = React.useState<CreateSourceMode>("text")
  const [textInput, setTextInput] = React.useState("")
  const [selectedFiles, setSelectedFiles] = React.useState<File[]>([])
  /** Кадастровые номера с последнего успешного превью (текст или файлы). */
  const [cadastralPreview, setCadastralPreview] = React.useState<string[]>([])
  const [isParsingFile, setIsParsingFile] = React.useState(false)
  const [isDragActive, setIsDragActive] = React.useState(false)
  const [isCreatingTask, setIsCreatingTask] = React.useState(false)
  const [connection, setConnection] = React.useState<ConnectionMode>("connecting")
  const [balance, setBalance] = React.useState<number | null | undefined>(undefined)
  const [balanceFetchFailed, setBalanceFetchFailed] = React.useState(false)

  const fileInputRef = React.useRef<HTMLInputElement>(null)
  const pollRef = React.useRef<ReturnType<typeof setInterval> | null>(null)
  const hasLoadedRef = React.useRef(false)
  const statusByTaskRef = React.useRef<Map<string, NspdTaskStatus>>(new Map())
  const snapshotInitializedRef = React.useRef(false)
  const socketRef = React.useRef<Socket | null>(null)

  const refreshTasks = React.useCallback(async () => {
    const data = await listNspdTasks()
    setTasks(data)
  }, [])

  const startPolling = React.useCallback(() => {
    if (pollRef.current) return
    pollRef.current = setInterval(() => {
      void refreshTasks().catch(() => {})
    }, 12_000)
  }, [refreshTasks])

  const stopPolling = React.useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current)
      pollRef.current = null
    }
  }, [])

  React.useEffect(() => {
    void refreshTasks()
      .catch(() => toast.error("Не удалось загрузить задачи"))
      .finally(() => {
        setLoading(false)
        hasLoadedRef.current = true
      })
  }, [refreshTasks])

  React.useEffect(() => {
    let cancelled = false

    async function loadBalance() {
      try {
        const b = await getNspdApiBalance()
        if (!cancelled) {
          setBalanceFetchFailed(false)
          setBalance(b.balance)
        }
      } catch {
        if (!cancelled) {
          setBalanceFetchFailed(true)
          setBalance(undefined)
        }
      }
    }

    void loadBalance()
    return () => {
      cancelled = true
    }
  }, [])

  React.useEffect(() => {
    let cancelled = false

    const applySnapshot = (incoming: NspdTask[]) => {
      const nextMap = new Map<string, NspdTaskStatus>()
      incoming.forEach((task) => {
        nextMap.set(task.id, task.status)
        const prev = statusByTaskRef.current.get(task.id)
        if (!hasLoadedRef.current || !snapshotInitializedRef.current || prev === task.status) return
        if (task.status === "completed") {
          toast.success(`${task.title} завершена`)
        }
        if (task.status === "warning") {
          toast.warning(`${task.title}: частичный результат`)
        }
        if (task.status === "failed") {
          toast.error(`${task.title}: сбой`)
        }
      })
      snapshotInitializedRef.current = true
      statusByTaskRef.current = nextMap
      setTasks(incoming)
    }

    function startFallback(message?: string) {
      if (cancelled) return
      if (message) toast.error(message)
      setConnection("polling")
      startPolling()
    }

    async function connectSocket() {
      setConnection("connecting")
      let connectErrorToastShown = false
      const response = await fetch("/api/nspd/realtime-auth", { cache: "no-store" })
      const payload = (await response.json()) as NspdRealtimeAuthResponse & { message?: string }

      if (!response.ok || cancelled) {
        startFallback(payload?.message ?? "Live-обновления недоступны, включён опрос списка.")
        return
      }

      if (!payload?.socketIo?.origin || !payload.socketIo.path) {
        startFallback("Некорректный ответ realtime.")
        return
      }

      const socket: Socket = io(payload.socketIo.origin, {
        path: payload.socketIo.path,
        auth: payload.socketIo.auth,
        autoConnect: false,
        reconnection: true,
        reconnectionDelay: 800,
        reconnectionDelayMax: 4000,
        transports: ["websocket", "polling"],
      })

      socketRef.current = socket

      socket.on("connect", () => {
        if (cancelled) return
        setConnection("live")
        stopPolling()
      })

      socket.on("disconnect", () => {
        if (cancelled) return
        startFallback()
      })

      socket.on("connect_error", () => {
        if (cancelled) return
        if (!connectErrorToastShown) {
          connectErrorToastShown = true
          toast.error("Ошибка подключения к каналу обновлений.")
        }
        startFallback()
      })

      socket.on("tasks_snapshot", (body: { tasks?: NspdTask[] }) => {
        if (!Array.isArray(body.tasks)) return
        applySnapshot(body.tasks)
      })

      socket.connect()
    }

    void connectSocket().catch(() => {
      if (!cancelled) startFallback("Не удалось подключиться к каналу обновлений.")
    })

    return () => {
      cancelled = true
      socketRef.current?.disconnect()
      socketRef.current = null
      stopPolling()
    }
  }, [startPolling, stopPolling])

  React.useEffect(() => {
    if (!openTaskId) return
    if (!tasks.some((task) => task.id === openTaskId)) {
      setOpenTaskId(null)
    }
  }, [openTaskId, tasks])

  const selectedTask = React.useMemo(
    () => (openTaskId ? tasks.find((task) => task.id === openTaskId) ?? null : null),
    [openTaskId, tasks]
  )

  const filteredTasks = React.useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return tasks
    return tasks.filter((task) => {
      const haystack = `${task.id} ${task.title} ${task.cadastralNumbers.join(" ")}`.toLowerCase()
      return haystack.includes(q)
    })
  }, [tasks, query])

  const metrics = React.useMemo(() => {
    const active = tasks.filter((t) => t.status === "processing").length
    const done = tasks.filter((t) => t.status === "completed").length
    const issues = tasks.filter((t) => t.status === "failed" || t.status === "warning").length
    return { total: tasks.length, active, done, issues }
  }, [tasks])

  async function processSelectedFiles(files: File[]) {
    if (files.length === 0) return
    setSelectedFiles(files)
    setIsParsingFile(true)
    try {
      const preview = await previewNspdTaskFiles(files)
      setCadastralPreview(preview.numbers)
      toast.success(`Найдено кадастровых номеров: ${preview.count}`)
    } catch {
      setCadastralPreview([])
      toast.error("Не удалось разобрать файлы")
    } finally {
      setIsParsingFile(false)
    }
  }

  async function handlePreviewText() {
    if (!textInput.trim()) {
      toast.error("Введите текст с кадастровыми номерами")
      return
    }
    setIsParsingFile(true)
    try {
      const preview = await previewNspdTaskText(textInput)
      setCadastralPreview(preview.numbers)
      toast.success(`Найдено кадастровых номеров: ${preview.count}`)
    } catch {
      toast.error("Не удалось разобрать текст")
    } finally {
      setIsParsingFile(false)
    }
  }

  async function handleCreateTask() {
    if (isCreatingTask) return
    setOpenTaskId(null)
    try {
      if (sourceMode === "text") {
        if (!textInput.trim()) {
          toast.error("Введите текст")
          return
        }
        setIsCreatingTask(true)
        await createNspdTaskFromText(textInput)
        setTextInput("")
        setCadastralPreview([])
        await refreshTasks()
        toast.success("Задача добавлена")
        return
      }
      if (selectedFiles.length === 0) {
        toast.error("Выберите файл")
        return
      }
      if (cadastralPreview.length === 0) {
        toast.error("Сначала загрузите файлы и дождитесь разбора или нажмите «Проверить» для текста")
        return
      }
      setIsCreatingTask(true)
      await createNspdTaskFromFiles(selectedFiles)
      setSelectedFiles([])
      setCadastralPreview([])
      if (fileInputRef.current) fileInputRef.current.value = ""
      await refreshTasks()
      toast.success("Задача добавлена")
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Не удалось создать задачу")
    } finally {
      setIsCreatingTask(false)
    }
  }

  async function refreshOpenDetail() {
    if (!openTaskId) return
    setDetailRefreshing(true)
    try {
      const next = await getNspdTask(openTaskId)
      setTasks((prev) => prev.map((t) => (t.id === next.id ? next : t)))
    } catch {
      toast.error("Не удалось обновить карточку задачи")
    } finally {
      setDetailRefreshing(false)
    }
  }

  const handleRun = React.useCallback(async (taskId: string) => {
    setActionPending({ taskId, kind: "run" })
    try {
      const next = await runNspdTask(taskId)
      setTasks((prev) => prev.map((t) => (t.id === next.id ? next : t)))
      toast.success("Задача запущена")
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Не удалось запустить")
    } finally {
      setActionPending(null)
    }
  }, [])

  const handleStop = React.useCallback(async (taskId: string) => {
    setActionPending({ taskId, kind: "stop" })
    try {
      const next = await stopNspdTask(taskId)
      setTasks((prev) => prev.map((t) => (t.id === next.id ? next : t)))
      toast.success("Команда остановки отправлена")
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Не удалось остановить")
    } finally {
      setActionPending(null)
    }
  }, [])

  const handleRepeat = React.useCallback(async (taskId: string) => {
    setActionPending({ taskId, kind: "repeat" })
    try {
      await repeatNspdTask(taskId)
      await refreshTasks()
      toast.success("Создана повторная задача")
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Не удалось повторить")
    } finally {
      setActionPending(null)
    }
  }, [refreshTasks])

  const confirmDelete = React.useCallback(async () => {
    if (!deleteTargetId) return
    const id = deleteTargetId
    try {
      await deleteNspdTask(id)
      setOpenTaskId((prev) => (prev === id ? null : prev))
      await refreshTasks()
      toast.success("Задача удалена")
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Не удалось удалить")
    } finally {
      setDeleteTargetId(null)
    }
  }, [deleteTargetId, refreshTasks])

  const [sorting, setSorting] = React.useState<SortingState>([{ id: "createdAt", desc: true }])

  const columns = React.useMemo<ColumnDef<NspdTask>[]>(
    () => [
      {
        accessorKey: "title",
        header: "Задача",
        cell: ({ row }) => {
          const task = row.original
          return (
            <div className="max-w-[220px] space-y-0.5 md:max-w-[320px]">
              <div className="truncate font-medium">{task.title}</div>
              <div className="truncate font-mono text-[11px] text-muted-foreground">{task.id}</div>
            </div>
          )
        },
      },
      {
        accessorKey: "status",
        header: "Статус",
        cell: ({ row }) => <NspdStatusBadge status={row.original.status} compact className="font-normal" />,
      },
      {
        accessorKey: "progress",
        header: "Прогресс",
        cell: ({ row }) => {
          const value = row.original.progress
          return (
            <div className="flex min-w-[100px] items-center gap-2">
              <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
                <div className="h-full rounded-full bg-primary" style={{ width: `${value}%` }} />
              </div>
              <span className="w-8 text-end text-xs tabular-nums text-muted-foreground">{value}%</span>
            </div>
          )
        },
      },
      {
        id: "counts",
        header: "Счётчики",
        accessorFn: (row) => row.processedCount + row.cadastralNumbers.length,
        cell: ({ row }) => (
          <span className="tabular-nums text-muted-foreground">
            {row.original.processedCount}/{row.original.cadastralNumbers.length}
          </span>
        ),
      },
      {
        accessorKey: "createdAt",
        header: "Создана",
        cell: ({ row }) => (
          <span className="text-muted-foreground">{formatServerDate(row.original.createdAt)}</span>
        ),
      },
      {
        id: "actions",
        header: "",
        enableSorting: false,
        cell: ({ row }) => {
          const task = row.original
          const busy = actionPending?.taskId === task.id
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
                      setOpenTaskId(task.id)
                    }}
                  >
                    Открыть детали
                  </DropdownMenuItem>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem
                    disabled={busy || !(task.status === "pending" || task.status === "stopped" || task.status === "failed")}
                    onClick={() => void handleRun(task.id)}
                  >
                    Запуск
                  </DropdownMenuItem>
                  <DropdownMenuItem disabled={busy || task.status !== "processing"} onClick={() => void handleStop(task.id)}>
                    Стоп
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    disabled={
                      busy ||
                      !(task.status === "completed" || task.status === "warning" || task.status === "failed")
                    }
                    onClick={() => void handleRepeat(task.id)}
                  >
                    Повторить
                  </DropdownMenuItem>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem className="text-destructive focus:text-destructive" onClick={() => setDeleteTargetId(task.id)}>
                    Удалить
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          )
        },
      },
    ],
    [actionPending, handleRepeat, handleRun, handleStop]
  )

  const table = useReactTable({
    data: filteredTasks,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  })

  const connectionBadge =
    connection === "live" ? (
      <Badge variant="secondary" className="gap-1 font-normal">
        <HugeiconsIcon icon={WifiConnected01Icon} strokeWidth={2} className="size-3.5" />
        Live
      </Badge>
    ) : connection === "polling" ? (
      <Badge variant="outline" className="gap-1 font-normal">
        <HugeiconsIcon icon={CloudServerIcon} strokeWidth={2} className="size-3.5" />
        Опрос
      </Badge>
    ) : (
      <Badge variant="outline" className="gap-1 font-normal">
        <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-3.5 animate-spin" />
        Подключение
      </Badge>
    )

  const detailOpen = Boolean(selectedTask)

  const panelPending =
    selectedTask && actionPending?.taskId === selectedTask.id ? actionPending.kind : null

  return (
    <div className="mx-auto flex w-full max-w-[1640px] flex-col gap-3">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Card size="sm" className="border-border/60 bg-card/70 shadow-none">
          <CardHeader className="gap-1 pb-0">
            <CardDescription className="text-xs">Всего задач</CardDescription>
            <CardTitle className="font-heading text-3xl leading-none tabular-nums">{metrics.total}</CardTitle>
          </CardHeader>
        </Card>
        <Card size="sm" className="border-border/60 bg-card/70 shadow-none">
          <CardHeader className="gap-1 pb-0">
            <CardDescription className="text-xs">В работе</CardDescription>
            <CardTitle className="font-heading text-3xl leading-none tabular-nums">{metrics.active}</CardTitle>
          </CardHeader>
        </Card>
        <Card size="sm" className="border-border/60 bg-card/70 shadow-none">
          <CardHeader className="gap-1 pb-0">
            <CardDescription className="text-xs">Завершено</CardDescription>
            <CardTitle className="font-heading text-3xl leading-none tabular-nums text-emerald-700 dark:text-emerald-400">
              {metrics.done}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card size="sm" className="border-border/60 bg-card/70 shadow-none">
          <CardHeader className="gap-1 pb-0">
            <CardDescription className="text-xs">Предупреждения / сбои</CardDescription>
            <CardTitle className="font-heading text-3xl leading-none tabular-nums text-destructive">{metrics.issues}</CardTitle>
          </CardHeader>
        </Card>
      </div>

      <div className="grid items-start gap-3 xl:grid-cols-12">
        <Card className="order-2 border-border/60 xl:order-1 xl:col-span-4">
          <CardHeader>
            <CardTitle className="font-heading text-base">Новая задача</CardTitle>
            <CardDescription>Текст или файлы с кадастровыми номерами отправляются в сервис NSPD.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <Tabs
              value={sourceMode}
              onValueChange={(value) => {
                const next = value as CreateSourceMode
                setSourceMode(next)
                setCadastralPreview([])
                if (next === "text") {
                  setSelectedFiles([])
                  if (fileInputRef.current) fileInputRef.current.value = ""
                }
              }}
              className="w-full"
            >
              <TabsList className="flex h-11 w-full items-center gap-1 rounded-2xl p-1">
                <TabsTrigger value="text" className="h-9 flex-1 rounded-xl py-0 text-sm">
                  Текст
                </TabsTrigger>
                <TabsTrigger value="file" className="h-9 flex-1 rounded-xl py-0 text-sm">
                  Файлы
                </TabsTrigger>
              </TabsList>
            </Tabs>

            {sourceMode === "text" ? (
              <div className="space-y-2">
                <Label htmlFor="nspd-task-text" className="text-xs uppercase tracking-wide text-muted-foreground">
                  Кадастровые номера
                </Label>
                <Textarea
                  id="nspd-task-text"
                  value={textInput}
                  onChange={(e) => {
                    setTextInput(e.target.value)
                    if (cadastralPreview.length > 0) setCadastralPreview([])
                  }}
                  placeholder="Например: 77:01:0004012:3882 или несколько номеров через запятую и перенос строки."
                  rows={4}
                  className="min-h-28 rounded-2xl px-3 py-2 text-sm leading-relaxed"
                />
                <div className="w-full">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="w-full"
                    onClick={() => void handlePreviewText()}
                    disabled={isParsingFile}
                  >
                    {isParsingFile ? (
                      <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-4 animate-spin" />
                    ) : null}
                    Проверить текст
                  </Button>
                </div>
              </div>
            ) : (
              <div className="space-y-2">
                <Label className="text-xs uppercase tracking-wide text-muted-foreground">Файлы</Label>
                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  accept=".xlsx,.xls,.ods,.csv,.txt,.json,.xml,.md,.log"
                  className="hidden"
                  onChange={(e) => void processSelectedFiles(Array.from(e.target.files ?? []))}
                />
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  onDragEnter={(e) => {
                    e.preventDefault()
                    setIsDragActive(true)
                  }}
                  onDragOver={(e) => {
                    e.preventDefault()
                    setIsDragActive(true)
                  }}
                  onDragLeave={(e) => {
                    e.preventDefault()
                    setIsDragActive(false)
                  }}
                  onDrop={(e) => {
                    e.preventDefault()
                    setIsDragActive(false)
                    void processSelectedFiles(Array.from(e.dataTransfer.files ?? []))
                  }}
                  className={cn(
                    "flex w-full flex-col items-center gap-2 rounded-2xl border-2 border-dashed px-4 py-6 text-center transition-colors",
                    isDragActive ? "border-primary bg-primary/5" : "border-border bg-muted/20 hover:border-primary/50"
                  )}
                >
                  <div className="flex size-11 items-center justify-center rounded-full border bg-background">
                    <HugeiconsIcon icon={FolderUploadIcon} strokeWidth={2} className="size-5 text-muted-foreground" />
                  </div>
                  <p className="text-sm font-medium">Перетащите файлы сюда или нажмите для выбора</p>
                  <p className="text-xs text-muted-foreground">Excel, ODS, CSV, TXT, JSON, XML и др.</p>
                </button>
                {selectedFiles.length > 0 ? (
                  <div className="space-y-2">
                    <div className="rounded-2xl border bg-muted/15 px-3 py-2 text-xs text-muted-foreground">
                      Выбрано файлов: {selectedFiles.length}
                      {isParsingFile ? " · разбор…" : cadastralPreview.length ? ` · кадастров: ${cadastralPreview.length}` : ""}
                    </div>
                    <div className="flex flex-col gap-2">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        className="w-full"
                        onClick={() => {
                          setSelectedFiles([])
                          setCadastralPreview([])
                          if (fileInputRef.current) fileInputRef.current.value = ""
                        }}
                      >
                        Очистить
                      </Button>
                      <p className="text-xs text-muted-foreground">
                        {selectedFiles.slice(0, 2).map((file) => file.name).join(", ")}
                        {selectedFiles.length > 2 ? ` и ещё ${selectedFiles.length - 2}` : ""}
                      </p>
                    </div>
                  </div>
                ) : null}
              </div>
            )}

            {cadastralPreview.length > 0 ? (
              <div className="space-y-2 rounded-2xl border border-border/60 bg-muted/15 p-3">
                <p className="text-xs font-medium text-muted-foreground">
                  Найденные кадастровые номера
                  <span className="ms-1 tabular-nums text-foreground">({cadastralPreview.length})</span>
                </p>
                <div className="max-h-44 overflow-y-auto overscroll-contain">
                  <div className="flex flex-wrap gap-1.5">
                    {cadastralPreview.map((cn) => (
                      <span
                        key={cn}
                        className="inline-flex max-w-full rounded-full border border-border/80 bg-background px-2 py-0.5 font-mono text-[11px] leading-snug break-all"
                      >
                        {cn}
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            ) : null}

            <div className="border-t pt-2">
              <Button
                type="button"
                className="w-full"
                onClick={() => void handleCreateTask()}
                disabled={loading || isCreatingTask}
              >
                {isCreatingTask ? (
                  <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-4 animate-spin" />
                ) : (
                  <HugeiconsIcon icon={Add01Icon} strokeWidth={2} className="size-4" />
                )}
                Добавить задачу
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card className="order-1 border-border/60 xl:order-2 xl:col-span-8">
          <CardHeader className="gap-2 space-y-0">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
              <div className="space-y-1">
                <CardTitle className="font-heading text-base">Очередь</CardTitle>
                <CardDescription>Статусы обновляются автоматически.</CardDescription>
              </div>
              <div className="flex flex-wrap items-center gap-2 lg:justify-end">
                <div className="flex flex-wrap items-center gap-2">
                  {connectionBadge}
                  <span
                    className="text-xs text-muted-foreground"
                    title="Баланс API-ключа"
                  >
                    Баланс API:{" "}
                    <span className="font-medium text-foreground">
                      {balanceFetchFailed ? (
                        <span className="text-destructive">не удалось загрузить</span>
                      ) : balance === undefined ? (
                        <span className="tabular-nums text-muted-foreground">…</span>
                      ) : balance === null ? (
                        <span className="text-muted-foreground">н/д</span>
                      ) : (
                        <span className="tabular-nums">{balance}</span>
                      )}
                    </span>
                  </span>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="shrink-0"
                  onClick={() => {
                    void refreshTasks()
                      .then(() => toast.success("Список обновлён"))
                      .catch(() => toast.error("Не удалось обновить"))
                    void getNspdApiBalance()
                      .then((b) => {
                        setBalanceFetchFailed(false)
                        setBalance(b.balance)
                      })
                      .catch(() => {
                        setBalanceFetchFailed(true)
                        setBalance(undefined)
                      })
                  }}
                  disabled={loading}
                >
                  <HugeiconsIcon icon={ArrowReloadHorizontalIcon} strokeWidth={2} className="size-4" />
                  Обновить
                </Button>
              </div>
            </div>
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Поиск по названию, ID или кадастровому номеру…"
              className="w-full"
            />
          </CardHeader>
          <CardContent className={cn("flex flex-col", isMobile ? "gap-3" : "min-h-[320px]")}>
            {isMobile ? (
              <div className="space-y-2">
                {filteredTasks.length === 0 ? (
                  <div className="rounded-2xl border border-border/60 bg-card/40 px-4 py-8 text-center text-sm text-muted-foreground">
                    {loading ? "Загрузка…" : "Задач пока нет"}
                  </div>
                ) : (
                  filteredTasks.map((task) => {
                    const busy = actionPending?.taskId === task.id
                    const canRun = task.status === "pending" || task.status === "stopped" || task.status === "failed"
                    const canStop = task.status === "processing"
                    const canRepeat =
                      task.status === "completed" || task.status === "warning" || task.status === "failed"
                    return (
                      <div
                        key={task.id}
                        role="button"
                        tabIndex={0}
                        onClick={() => setOpenTaskId(task.id)}
                        onKeyDown={(event) => {
                          if (event.key === "Enter" || event.key === " ") {
                            event.preventDefault()
                            setOpenTaskId(task.id)
                          }
                        }}
                        className="space-y-3 rounded-2xl border border-border/60 bg-card/40 p-3"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium">{task.title}</p>
                            <p className="truncate font-mono text-[11px] text-muted-foreground">{task.id}</p>
                          </div>
                          <NspdStatusBadge status={task.status} compact className="shrink-0" />
                        </div>
                        <div className="space-y-1">
                          <div className="flex justify-between text-[11px] text-muted-foreground">
                            <span>Прогресс</span>
                            <span>{task.progress}%</span>
                          </div>
                          <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                            <div className="h-full rounded-full bg-primary" style={{ width: `${task.progress}%` }} />
                          </div>
                        </div>
                        <div className="flex items-center justify-between text-xs text-muted-foreground">
                          <span>
                            {task.processedCount}/{task.cadastralNumbers.length}
                          </span>
                          <span>{formatServerDate(task.createdAt)}</span>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={(event) => {
                              event.stopPropagation()
                              setOpenTaskId(task.id)
                            }}
                          >
                            Открыть
                          </Button>
                          {canRun ? (
                            <Button
                              type="button"
                              size="sm"
                              onClick={(event) => {
                                event.stopPropagation()
                                void handleRun(task.id)
                              }}
                              disabled={busy}
                            >
                              {busy ? (
                                <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-4 animate-spin" />
                              ) : (
                                <HugeiconsIcon icon={PlayCircleIcon} strokeWidth={2} className="size-4" />
                              )}
                              Запуск
                            </Button>
                          ) : null}
                          {canStop ? (
                            <Button
                              type="button"
                              size="sm"
                              variant="secondary"
                              onClick={(event) => {
                                event.stopPropagation()
                                void handleStop(task.id)
                              }}
                              disabled={busy}
                            >
                              {busy ? (
                                <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-4 animate-spin" />
                              ) : (
                                <HugeiconsIcon icon={PauseCircleIcon} strokeWidth={2} className="size-4" />
                              )}
                              Стоп
                            </Button>
                          ) : null}
                          {canRepeat ? (
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              onClick={(event) => {
                                event.stopPropagation()
                                void handleRepeat(task.id)
                              }}
                              disabled={busy}
                            >
                              {busy ? (
                                <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-4 animate-spin" />
                              ) : (
                                <HugeiconsIcon icon={RepeatIcon} strokeWidth={2} className="size-4" />
                              )}
                              Повторить
                            </Button>
                          ) : null}
                        </div>
                      </div>
                    )
                  })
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
                          {loading ? "Загрузка…" : "Задач пока нет"}
                        </TableCell>
                      </TableRow>
                    ) : (
                      table.getRowModel().rows.map((row) => {
                        const task = row.original
                        const selected = openTaskId === task.id
                        return (
                          <TableRow
                            key={row.id}
                            data-state={selected ? "selected" : undefined}
                            className="cursor-pointer"
                            onClick={() => setOpenTaskId(task.id)}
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
        <Sheet open={detailOpen} onOpenChange={(open) => !open && setOpenTaskId(null)}>
          <SheetContent
            side="right"
            className="!w-[40vw] !max-w-[40vw] min-w-0 gap-0 border-l p-0"
          >
            {selectedTask ? (
              <>
                <SheetHeader className="border-b p-4 text-start sm:p-6">
                  <SheetTitle className="font-heading text-start">Карточка задачи</SheetTitle>
                  <SheetDescription className="text-start">Детали, журнал и превью результата.</SheetDescription>
                </SheetHeader>
                <NspdTaskDetailPanel
                  task={selectedTask}
                  isRefreshing={detailRefreshing}
                  pending={panelPending}
                  onRefresh={() => void refreshOpenDetail()}
                  onRun={() => void handleRun(selectedTask.id)}
                  onStop={() => void handleStop(selectedTask.id)}
                  onRepeat={() => void handleRepeat(selectedTask.id)}
                  onDeleteClick={() => setDeleteTargetId(selectedTask.id)}
                />
              </>
            ) : null}
          </SheetContent>
        </Sheet>
      ) : (
        <Drawer open={detailOpen} onOpenChange={(open) => !open && setOpenTaskId(null)}>
          <DrawerContent className="flex max-h-[95vh] flex-col overflow-hidden">
            {selectedTask ? (
              <>
                <DrawerHeader className="border-b text-start">
                  <DrawerTitle>Карточка задачи</DrawerTitle>
                  <DrawerDescription>Детали, журнал и превью результата.</DrawerDescription>
                </DrawerHeader>
                <div className="min-h-0 flex-1 overflow-y-auto">
                  <NspdTaskDetailPanel
                    task={selectedTask}
                    isRefreshing={detailRefreshing}
                    pending={panelPending}
                    onRefresh={() => void refreshOpenDetail()}
                    onRun={() => void handleRun(selectedTask.id)}
                    onStop={() => void handleStop(selectedTask.id)}
                    onRepeat={() => void handleRepeat(selectedTask.id)}
                    onDeleteClick={() => setDeleteTargetId(selectedTask.id)}
                  />
                </div>
              </>
            ) : null}
          </DrawerContent>
        </Drawer>
      )}

      <AlertDialog open={Boolean(deleteTargetId)} onOpenChange={(open) => !open && setDeleteTargetId(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Удалить задачу?</AlertDialogTitle>
            <AlertDialogDescription>Действие необратимо: задача и связанные файлы будут удалены на сервисе.</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Отмена</AlertDialogCancel>
            <AlertDialogAction
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
              onClick={() => void confirmDelete()}
            >
              Удалить
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
