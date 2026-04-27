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
import { Textarea } from "@/components/ui/textarea"
import { HugeiconsIcon } from "@hugeicons/react"
import { FloppyDiskIcon } from "@hugeicons/core-free-icons"

export function TendersEmailSettings() {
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
        email_send_enabled: settings.email_send_enabled,
        email_recipients: settings.email_recipients,
        email_subject: settings.email_subject,
        email_send_empty: settings.email_send_empty,
      })
      setSettings(next)
      toast.success("Настройки почты сохранены")
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка сохранения")
    } finally {
      setSaving(false)
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Почта после прогона</CardTitle>
        <CardDescription className="space-y-2">
          <p>
            Отправка HTML-дайджеста отобранных тендеров после успешного парсинга.
          </p>
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        {loading || !settings ? (
          <Skeleton className="h-48 w-full max-w-2xl" />
        ) : (
          <>
            <div className="flex max-w-2xl items-center gap-3 rounded-lg border p-4">
              <Checkbox
                id="email-send-enabled"
                checked={settings.email_send_enabled}
                onCheckedChange={(c) =>
                  setSettings((s) => (s ? { ...s, email_send_enabled: Boolean(c) } : s))
                }
              />
              <div className="grid gap-0.5">
                <Label htmlFor="email-send-enabled" className="cursor-pointer">
                  Отправлять письма после прогона
                </Label>
                <p className="text-muted-foreground text-xs">
                  Если выключено, SMTP не используется (прогон завершается как обычно).
                </p>
              </div>
            </div>

            <div className="grid max-w-2xl gap-2">
              <Label htmlFor="email-recipients">Получатели</Label>
              <Textarea
                id="email-recipients"
                rows={3}
                className="min-h-[72px] resize-y font-mono text-sm"
                placeholder="a@example.com, b@example.com"
                value={settings.email_recipients}
                onChange={(e) => setSettings((s) => (s ? { ...s, email_recipients: e.target.value } : s))}
              />
              <p className="text-muted-foreground text-xs">Несколько адресов через запятую.</p>
            </div>

            <div className="grid max-w-2xl gap-2">
              <Label htmlFor="email-subject">Префикс темы письма</Label>
              <Input
                id="email-subject"
                value={settings.email_subject}
                onChange={(e) => setSettings((s) => (s ? { ...s, email_subject: e.target.value } : s))}
              />
              <p className="text-muted-foreground text-xs">К теме добавляется дата прогона.</p>
            </div>

            <div className="flex max-w-2xl items-center gap-3 rounded-lg border p-4">
              <Checkbox
                id="email-send-empty"
                checked={settings.email_send_empty}
                onCheckedChange={(c) =>
                  setSettings((s) => (s ? { ...s, email_send_empty: Boolean(c) } : s))
                }
              />
              <div className="grid gap-0.5">
                <Label htmlFor="email-send-empty" className="cursor-pointer">
                  Отправлять письмо, если нет новых тендеров
                </Label>
                <p className="text-muted-foreground text-xs">
                  Учитываются только тендеры, ещё не отправлявшиеся по ссылке; при пустом результате можно получить
                  короткое «пустое» уведомление.
                </p>
              </div>
            </div>

            <Button className="w-full gap-2 sm:w-auto" onClick={() => void onSave()} disabled={saving}>
              <HugeiconsIcon icon={FloppyDiskIcon} className="size-4" />
              {saving ? "Сохранение…" : "Сохранить настройки почты"}
            </Button>
          </>
        )}
      </CardContent>
    </Card>
  )
}
