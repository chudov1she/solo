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
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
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
import type { SchedulerJobRow } from "@/lib/tenders-types"
import {
  listSchedulerJobs,
  createSchedulerJob,
  patchSchedulerJob,
  deleteSchedulerJob,
  triggerSchedulerJob,
} from "@/lib/tenders-admin-api"

const WEEKDAYS = [
  { value: "0", label: "Пн" },
  { value: "1", label: "Вт" },
  { value: "2", label: "Ср" },
  { value: "3", label: "Чт" },
  { value: "4", label: "Пт" },
  { value: "5", label: "Сб" },
  { value: "6", label: "Вс" },
]

const HOURS = Array.from({ length: 24 }, (_, i) => i.toString().padStart(2, "0"))
const MINUTES = ["00", "15", "30", "45"]

function parseCronDays(cronExpr: string | null): Set<string> {
  if (!cronExpr) return new Set()
  const parts = cronExpr.split(" ")
  if (parts.length < 5) return new Set()
  const daysPart = parts[4] // 5-я часть — дни недели (0-6)
  if (daysPart === "*") return new Set(["0", "1", "2", "3", "4", "5", "6"])
  return new Set(daysPart.split(","))
}

function parseCronTime(cronExpr: string | null): { hour: string; minute: string } {
  if (!cronExpr) return { hour: "09", minute: "00" }
  const parts = cronExpr.split(" ")
  if (parts.length < 5) return { hour: "09", minute: "00" }
  return { hour: parts[1] || "09", minute: parts[0] || "00" }
}

function buildCronExpr(days: Set<string>, hour: string, minute: string): string {
  const daysList = Array.from(days).sort().join(",")
  return `${minute} ${hour} * * ${daysList || "*"}`
}

function formatNextRun(nextRun: string | null): string {
  if (!nextRun) return "—"
  try {
    const normalized = /([zZ]|[+-]\d{2}:\d{2})$/.test(nextRun) ? nextRun : `${nextRun}Z`
    return new Date(normalized).toLocaleString("ru-RU", {
      day: "2-digit",
      month: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      timeZone: "Europe/Moscow",
    })
  } catch {
    return nextRun
  }
}

export function TenderSchedulerCard({ onJobCreated }: { onJobCreated?: () => void }) {
  const [jobs, setJobs] = React.useState<SchedulerJobRow[]>([])
  const [loading, setLoading] = React.useState(true)
  const [selectedDays, setSelectedDays] = React.useState<Set<string>>(new Set(["0", "1", "2", "3", "4"]))
  const [hour, setHour] = React.useState("09")
  const [minute, setMinute] = React.useState("00")
  const [saving, setSaving] = React.useState(false)
  const [deleteConfirmJobId, setDeleteConfirmJobId] = React.useState<number | null>(null)

  const loadJobs = React.useCallback(async () => {
    try {
      const data = await listSchedulerJobs()
      setJobs(data)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка загрузки расписания")
    } finally {
      setLoading(false)
    }
  }, [])

  React.useEffect(() => {
    void loadJobs()
  }, [loadJobs])

  const toggleDay = (day: string) => {
    setSelectedDays((prev) => {
      const next = new Set(prev)
      if (next.has(day)) {
        next.delete(day)
      } else {
        next.add(day)
      }
      return next
    })
  }

  const handleCreate = async () => {
    if (selectedDays.size === 0) {
      toast.error("Выберите хотя бы один день недели")
      return
    }
    setSaving(true)
    try {
      await createSchedulerJob({
        name: "Автоматический прогон тендеров",
        trigger_type: "cron",
        cron_expr: buildCronExpr(selectedDays, hour, minute),
        timezone: "Europe/Moscow",
        enabled: true,
      })
      toast.success("Расписание создано")
      await loadJobs()
      onJobCreated?.()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка создания")
    } finally {
      setSaving(false)
    }
  }

  const handleToggle = async (job: SchedulerJobRow) => {
    try {
      await patchSchedulerJob(job.id, { enabled: !job.enabled })
      toast.success(job.enabled ? "Расписание отключено" : "Расписание включено")
      await loadJobs()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка обновления")
    }
  }

  const handleDelete = async (jobId: number) => {
    try {
      await deleteSchedulerJob(jobId)
      toast.success("Расписание удалено")
      await loadJobs()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка удаления")
    } finally {
      setDeleteConfirmJobId(null)
    }
  }

  const handleTrigger = async (job: SchedulerJobRow) => {
    try {
      await triggerSchedulerJob(job.id)
      toast.success("Прогон запущен вручную")
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка запуска")
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-lg">Планировщик</CardTitle>
        <CardDescription>Настройте автоматический запуск по расписанию</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {loading ? (
          <div className="flex items-center justify-center py-8">
            <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-6 animate-spin" />
          </div>
        ) : jobs.length > 0 ? (
          <div className="space-y-3">
            {jobs.map((job) => {
              const days = parseCronDays(job.cron_expr)
              const time = parseCronTime(job.cron_expr)
              return (
                <div key={job.id} className="rounded-lg border bg-muted/30 p-3">
                  <div className="mb-2 flex items-start justify-between gap-2">
                    <div className="space-y-1">
                      <div className="text-sm font-medium">{job.name}</div>
                      <div className="flex flex-wrap gap-1">
                        {WEEKDAYS.map((wd) => (
                          <Badge
                            key={wd.value}
                            variant={days.has(wd.value) ? "default" : "outline"}
                            className="text-[10px]"
                          >
                            {wd.label}
                          </Badge>
                        ))}
                        <Badge variant="secondary" className="text-[10px]">
                          {time.hour}:{time.minute}
                        </Badge>
                      </div>
                      <div className="text-xs text-muted-foreground">
                        Следующий запуск (МСК): {formatNextRun(job.next_run_at)}
                      </div>
                    </div>
                    <Badge variant={job.enabled ? "default" : "secondary"}>
                      {job.enabled ? "Активно" : "Отключено"}
                    </Badge>
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:flex sm:flex-wrap">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => void handleToggle(job)}
                      className="w-full sm:w-auto"
                    >
                      {job.enabled ? "Отключить" : "Включить"}
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => void handleTrigger(job)}
                      disabled={!job.enabled}
                      className="w-full sm:w-auto"
                    >
                      <HugeiconsIcon icon={PlayCircleIcon} strokeWidth={2} className="size-4" />
                      Запустить сейчас
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      className="text-destructive"
                      onClick={() => setDeleteConfirmJobId(job.id)}
                      aria-label="Удалить расписание"
                    >
                      <HugeiconsIcon icon={Delete02Icon} strokeWidth={2} className="size-4" />
                    </Button>
                  </div>
                </div>
              )
            })}
          </div>
        ) : (
          <div className="space-y-4">
            <div className="space-y-2">
              <Label className="text-xs">Дни недели</Label>
              <div className="flex flex-wrap gap-2">
                {WEEKDAYS.map((day) => (
                  <label
                    key={day.value}
                    className="flex cursor-pointer items-center gap-1.5 rounded-md border bg-background px-2 py-1.5 text-sm hover:bg-muted"
                  >
                    <Checkbox
                      checked={selectedDays.has(day.value)}
                      onCheckedChange={() => toggleDay(day.value)}
                    />
                    {day.label}
                  </label>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="hour" className="text-xs">Час</Label>
                <Select value={hour} onValueChange={setHour}>
                  <SelectTrigger id="hour" className="h-9">
                    <SelectValue placeholder="Выберите час" />
                  </SelectTrigger>
                  <SelectContent>
                    {HOURS.map((h) => (
                      <SelectItem key={h} value={h}>
                        {h}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="minute" className="text-xs">Минута</Label>
                <Select value={minute} onValueChange={setMinute}>
                  <SelectTrigger id="minute" className="h-9">
                    <SelectValue placeholder="Выберите минуту" />
                  </SelectTrigger>
                  <SelectContent>
                    {MINUTES.map((m) => (
                      <SelectItem key={m} value={m}>
                        {m}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>

            <Button
              type="button"
              className="w-full"
              onClick={() => void handleCreate()}
              disabled={saving}
            >
              {saving ? (
                <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-4 animate-spin" />
              ) : (
                <HugeiconsIcon icon={Add01Icon} strokeWidth={2} className="size-4" />
              )}
              Создать расписание
            </Button>
          </div>
        )}
      </CardContent>

      <AlertDialog open={Boolean(deleteConfirmJobId)} onOpenChange={(open) => !open && setDeleteConfirmJobId(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Удалить расписание?</AlertDialogTitle>
            <AlertDialogDescription>
              {deleteConfirmJobId && jobs.find(j => j.id === deleteConfirmJobId) ? (
                <>Расписание "{jobs.find(j => j.id === deleteConfirmJobId)!.name}" будет удалено. Это действие необратимо.</>
              ) : (
                <>Это расписание будет удалено. Это действие необратимо.</>
              )}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Отмена</AlertDialogCancel>
            <AlertDialogAction
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
              onClick={() => deleteConfirmJobId && void handleDelete(deleteConfirmJobId)}
            >
              Удалить
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </Card>
  )
}
