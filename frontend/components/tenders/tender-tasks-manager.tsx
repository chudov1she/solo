"use client"

import * as React from "react"
import { toast } from "sonner"
import {
  Add01Icon,
  Delete02Icon,
  Loading03Icon,
  PlayCircleIcon,
} from "@hugeicons/core-free-icons"
import { HugeiconsIcon } from "@hugeicons/react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Drawer, DrawerContent, DrawerDescription, DrawerFooter, DrawerHeader, DrawerTitle, DrawerTrigger } from "@/components/ui/drawer"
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
import type { TenderTaskRow, PlatformRow } from "@/lib/tenders-types"
import {
  listTasks,
  listPlatforms,
  createTask,
  deleteTask,
  triggerRun,
} from "@/lib/tenders-admin-api"

export function TenderTasksManager({ 
  onTaskRun 
}: { 
  onTaskRun?: () => void 
}) {
  const [tasks, setTasks] = React.useState<TenderTaskRow[]>([])
  const [platforms, setPlatforms] = React.useState<PlatformRow[]>([])
  const [loading, setLoading] = React.useState(true)
  const [platformsLoading, setPlatformsLoading] = React.useState(true)
  
  // Форма создания задачи
  const [name, setName] = React.useState("")
  const [selected, setSelected] = React.useState<Record<string, boolean>>({})
  const [days, setDays] = React.useState<Record<string, string>>({})
  const [saving, setSaving] = React.useState(false)
  const [running, setRunning] = React.useState<Record<number, boolean>>({})
  const [deleteConfirmTaskId, setDeleteConfirmTaskId] = React.useState<number | null>(null)
  const [createOpen, setCreateOpen] = React.useState(false)
  const loadTasks = React.useCallback(async () => {
    try {
      const data = await listTasks(100)
      setTasks(data)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка загрузки задач")
    } finally {
      setLoading(false)
    }
  }, [])

  const loadPlatforms = React.useCallback(async () => {
    try {
      const data = await listPlatforms()
      setPlatforms(data.filter(p => p.enabled))
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка загрузки площадок")
    } finally {
      setPlatformsLoading(false)
    }
  }, [])

  React.useEffect(() => {
    void loadTasks()
    void loadPlatforms()
  }, [loadTasks, loadPlatforms])

  const toggle = (code: string, checked: boolean, defaultDays: number) => {
    setSelected((s) => ({ ...s, [code]: checked }))
    if (checked) {
      setDays((d) => ({ ...d, [code]: d[code] ?? String(defaultDays) }))
    }
  }

  const handleCreate = async () => {
    const codes = Object.entries(selected)
      .filter(([, v]) => v)
      .map(([c]) => c)
    if (!name.trim()) {
      toast.error("Укажите название задачи")
      return
    }
    if (codes.length === 0) {
      toast.error("Выберите хотя бы одну площадку")
      return
    }
    const overrides: Record<string, number> = {}
    for (const c of codes) {
      const p = platforms.find((x) => x.code === c)
      const raw = days[c] ?? String(p?.days_back ?? 7)
      const n = Math.min(365, Math.max(0, Number(raw) || 0))
      if (p && n !== p.days_back) {
        overrides[c] = n
      }
    }
    setSaving(true)
    try {
      await createTask({
        name: name.trim(),
        platform_codes: codes,
        days_overrides: Object.keys(overrides).length ? overrides : undefined,
      })
      toast.success("Задача создана")
      setName("")
      setSelected({})
      setDays({})
      setCreateOpen(false)
      await loadTasks()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка создания")
    } finally {
      setSaving(false)
    }
  }

  const handleRun = async (task: TenderTaskRow) => {
    setRunning((r) => ({ ...r, [task.id]: true }))
    try {
      const out = await triggerRun(false, task.id)
      toast.success(`Прогон #${out.run_id} запущен`)
      onTaskRun?.()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка запуска")
    } finally {
      setRunning((r) => ({ ...r, [task.id]: false }))
    }
  }

  const handleDelete = async (taskId: number) => {
    try {
      await deleteTask(taskId)
      toast.success("Задача удалена")
      await loadTasks()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка удаления")
    } finally {
      setDeleteConfirmTaskId(null)
    }
  }

  return (
    <Card>
      <CardHeader>
        <div className="flex items-start justify-between gap-3">
          <div>
            <CardTitle className="text-lg">Задачи</CardTitle>
            <CardDescription>Быстрый запуск сохраненных задач</CardDescription>
          </div>
          <Drawer open={createOpen} onOpenChange={setCreateOpen} direction="right">
            <DrawerTrigger asChild>
              <Button type="button" size="sm" className="gap-2">
                <HugeiconsIcon icon={Add01Icon} strokeWidth={2} className="size-4" />
                Новая
              </Button>
            </DrawerTrigger>
            <DrawerContent
              className="fixed right-0 top-0 h-full"
              style={{ width: "min(560px,100vw)", maxWidth: "100vw" }}
            >
              <div className="flex h-full flex-col">
                <DrawerHeader>
                  <DrawerTitle>Новая задача</DrawerTitle>
                  <DrawerDescription>Выберите площадки и глубину парсинга</DrawerDescription>
                </DrawerHeader>
                <div className="flex-1 overflow-y-auto px-4 pb-4">
                  <div className="space-y-4">
                    <div className="space-y-2">
                      <Label htmlFor="task-name" className="text-xs">Название</Label>
                      <Input 
                        id="task-name" 
                        value={name} 
                        onChange={(e) => setName(e.target.value)} 
                        placeholder="Например: Еженедельный сбор"
                        className="h-9"
                      />
                    </div>

                    {platformsLoading ? (
                      <div className="flex items-center justify-center py-8">
                        <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-5 animate-spin" />
                      </div>
                    ) : (
                      <div className="space-y-2">
                        <Label className="text-xs">Площадки и глубина (дней)</Label>
                        <div className="space-y-2">
                          {platforms.map((p) => (
                            <div key={p.code} className="grid grid-cols-[auto,1fr,86px] items-center gap-2 rounded-md border p-2">
                              <Checkbox
                                checked={Boolean(selected[p.code])}
                                onCheckedChange={(c) => toggle(p.code, Boolean(c), p.days_back)}
                              />
                              <div className="min-w-0">
                                <div className="font-mono text-xs">{p.code}</div>
                                <div className="truncate text-xs text-muted-foreground">{p.display_name}</div>
                              </div>
                              <Input
                                className="h-8 text-xs"
                                disabled={!selected[p.code]}
                                value={days[p.code] ?? String(p.days_back)}
                                onChange={(e) => setDays((d) => ({ ...d, [p.code]: e.target.value }))}
                                type="number"
                                min={0}
                                max={365}
                              />
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
                <DrawerFooter>
                  <Button
                    type="button"
                    className="w-full"
                    onClick={() => void handleCreate()}
                    disabled={saving || platformsLoading}
                  >
                    {saving ? (
                      <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-4 animate-spin" />
                    ) : (
                      <HugeiconsIcon icon={Add01Icon} strokeWidth={2} className="size-4" />
                    )}
                    Создать задачу
                  </Button>
                </DrawerFooter>
              </div>
            </DrawerContent>
          </Drawer>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {loading ? (
          <div className="flex items-center justify-center py-8">
            <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-6 animate-spin" />
          </div>
        ) : tasks.length > 0 ? (
          <div className="space-y-3">
            <h3 className="text-sm font-medium">Сохранённые задачи</h3>
            {tasks.map((task) => (
              <div key={task.id} className="rounded-lg border bg-muted/30 p-3">
                <div className="mb-2 flex items-start justify-between gap-2">
                  <div className="space-y-1">
                    <div className="text-sm font-medium">{task.name}</div>
                    <div className="flex flex-wrap gap-1">
                      {task.platform_codes.map((code) => (
                        <Badge key={code} variant="secondary" className="text-[10px] font-mono">
                          {code}
                        </Badge>
                      ))}
                    </div>
                  </div>
                </div>
                <div className="grid grid-cols-1 gap-2 sm:flex sm:flex-wrap">
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => void handleRun(task)}
                    disabled={running[task.id]}
                    className="w-full sm:w-auto"
                  >
                    {running[task.id] ? (
                      <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-4 animate-spin" />
                    ) : (
                      <HugeiconsIcon icon={PlayCircleIcon} strokeWidth={2} className="size-4" />
                    )}
                    Запустить
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    className="text-destructive"
                    onClick={() => setDeleteConfirmTaskId(task.id)}
                    aria-label="Удалить задачу"
                  >
                    <HugeiconsIcon icon={Delete02Icon} strokeWidth={2} className="size-4" />
                  </Button>
                </div>
              </div>
            ))}
          </div>
        ) : null}

        {!loading && tasks.length === 0 ? (
          <div className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
            Пока нет задач. Нажмите <span className="font-medium text-foreground">"Новая"</span>, чтобы создать первую.
          </div>
        ) : null}
      </CardContent>

      <AlertDialog open={Boolean(deleteConfirmTaskId)} onOpenChange={(open) => !open && setDeleteConfirmTaskId(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Удалить задачу?</AlertDialogTitle>
            <AlertDialogDescription>
              {deleteConfirmTaskId && tasks.find(t => t.id === deleteConfirmTaskId) ? (
                <>Задача "{tasks.find(t => t.id === deleteConfirmTaskId)!.name}" будет удалена. Это действие необратимо.</>
              ) : (
                <>Эта задача будет удалена. Это действие необратимо.</>
              )}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Отмена</AlertDialogCancel>
            <AlertDialogAction
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
              onClick={() => deleteConfirmTaskId && void handleDelete(deleteConfirmTaskId)}
            >
              Удалить
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </Card>
  )
}
