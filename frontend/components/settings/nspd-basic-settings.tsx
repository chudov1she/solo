"use client"

import * as React from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { HugeiconsIcon } from "@hugeicons/react"
import { FloppyDiskIcon } from "@hugeicons/core-free-icons"

type NspdSettings = {
  task_execution_mode: "emulated" | "real"
  use_map_generation: boolean
  task_created_by: string
}

export function NspdBasicSettings() {
  const [settings, setSettings] = React.useState<NspdSettings | null>(null)
  const [loading, setLoading] = React.useState(true)
  const [saving, setSaving] = React.useState(false)

  const load = React.useCallback(async () => {
    setLoading(true)
    try {
      const response = await fetch("/api/nspd/settings", { cache: "no-store" })
      if (!response.ok) {
        throw new Error("Не удалось загрузить настройки")
      }
      const data = await response.json()
      setSettings({
        task_execution_mode: data.task_execution_mode,
        use_map_generation: data.use_map_generation,
        task_created_by: data.task_created_by,
      })
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Не удалось загрузить настройки")
    } finally {
      setLoading(false)
    }
  }, [])

  React.useEffect(() => {
    void load()
  }, [load])

  const onSave = async () => {
    if (!settings) {
      return
    }
    setSaving(true)
    try {
      const response = await fetch("/api/nspd/settings", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          task_execution_mode: settings.task_execution_mode,
          use_map_generation: settings.use_map_generation,
          task_created_by: settings.task_created_by,
        }),
      })

      if (!response.ok) {
        throw new Error("Не удалось сохранить настройки")
      }

      const updated = await response.json()
      setSettings({
        task_execution_mode: updated.task_execution_mode,
        use_map_generation: updated.use_map_generation,
        task_created_by: updated.task_created_by,
      })
      toast.success("Настройки сохранены")
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка сохранения")
    } finally {
      setSaving(false)
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Основные параметры</CardTitle>
        <CardDescription>
          Настройте режим работы сервиса NSPD
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        {loading || !settings ? (
          <Skeleton className="h-64 w-full max-w-2xl" />
        ) : (
          <>
            <div className="grid max-w-2xl gap-2">
              <Label>Режим работы</Label>
              <Select
                value={settings.task_execution_mode}
                onValueChange={(value: "emulated" | "real") =>
                  setSettings((s) => (s ? { ...s, task_execution_mode: value } : s))
                }
              >
              <SelectTrigger className="w-full sm:max-w-md">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="emulated">Тестовый режим</SelectItem>
                  <SelectItem value="real">Рабочий режим</SelectItem>
                </SelectContent>
              </Select>
              <p className="text-muted-foreground text-xs">
                В тестовом режиме используются демо-данные без реальных запросов к внешним API
              </p>
            </div>

            <div className="flex max-w-2xl items-center gap-3 rounded-lg border p-4">
              <Checkbox
                id="use-maps"
                checked={settings.use_map_generation}
                onCheckedChange={(c) =>
                  setSettings((s) => (s ? { ...s, use_map_generation: Boolean(c) } : s))
                }
              />
              <div className="grid gap-0.5">
                <Label htmlFor="use-maps" className="cursor-pointer">
                  Создавать карты объектов
                </Label>
                <p className="text-muted-foreground text-xs">
                  Автоматически создавать карты расположения объектов при обработке кадастров
                </p>
              </div>
            </div>

            <div className="grid max-w-2xl gap-2">
              <Label htmlFor="task-source">Подпись источника задач</Label>
              <Input
                id="task-source"
                type="text"
                value={settings.task_created_by}
                onChange={(e) =>
                  setSettings((s) => (s ? { ...s, task_created_by: e.target.value } : s))
                }
              />
              <p className="text-muted-foreground text-xs">
                Имя, которое будет указано как источник создания задач
              </p>
            </div>

            <Button className="w-full gap-2 sm:w-auto" onClick={() => void onSave()} disabled={saving}>
              <HugeiconsIcon icon={FloppyDiskIcon} className="size-4" />
              {saving ? "Сохранение…" : "Сохранить"}
            </Button>
          </>
        )}
      </CardContent>
    </Card>
  )
}
