"use client"

import * as React from "react"
import { toast } from "sonner"

import { getTendersSettings, patchTendersSettings } from "@/lib/tenders-admin-api"
import type { ServiceSettings } from "@/lib/tenders-types"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { HugeiconsIcon } from "@hugeicons/react"
import { FloppyDiskIcon } from "@hugeicons/core-free-icons"

export function TendersBasicSettings() {
  const [settings, setSettings] = React.useState<ServiceSettings | null>(null)
  const [loading, setLoading] = React.useState(true)
  const [saving, setSaving] = React.useState(false)

  const load = React.useCallback(async () => {
    setLoading(true)
    try {
      setSettings(await getTendersSettings())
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
      const next = await patchTendersSettings({
        min_tender_amount: settings.min_tender_amount,
        include_tenders_without_amount: settings.include_tenders_without_amount,
      })
      setSettings(next)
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
        <CardTitle>Параметры отбора</CardTitle>
        <CardDescription>
          Укажите минимальные требования к тендерам для включения в результаты
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        {loading || !settings ? (
          <Skeleton className="h-40 w-full max-w-2xl" />
        ) : (
          <>
            <div className="grid max-w-2xl gap-2">
              <Label htmlFor="min-amount">Минимальная сумма тендера (₽)</Label>
              <Input
                id="min-amount"
                type="number"
                min={0}
                value={settings.min_tender_amount}
                onChange={(e) =>
                  setSettings((s) => (s ? { ...s, min_tender_amount: Number(e.target.value) || 0 } : s))
                }
              />
              <p className="text-muted-foreground text-xs">
                Тендеры с суммой ниже этого значения не будут учитываться
              </p>
            </div>

            <div className="flex max-w-2xl items-center gap-3 rounded-lg border p-4">
              <Checkbox
                id="include-without-amount"
                checked={settings.include_tenders_without_amount}
                onCheckedChange={(c) =>
                  setSettings((s) => (s ? { ...s, include_tenders_without_amount: Boolean(c) } : s))
                }
              />
              <div className="grid gap-0.5">
                <Label htmlFor="include-without-amount" className="cursor-pointer">
                  Учитывать тендеры без указанной суммы
                </Label>
                <p className="text-muted-foreground text-xs">
                  Если включено, тендеры без суммы будут добавлены в результаты
                </p>
              </div>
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
