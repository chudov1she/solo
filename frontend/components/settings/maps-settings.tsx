"use client"

import * as React from "react"
import { toast } from "sonner"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { MapsRunsPanel } from "@/components/maps/maps-runs-panel"
import {
  getRealtyFilters,
  getRealtySearchSettings,
  updateRealtyFilters,
  updateRealtySearchSettings,
} from "@/lib/realty-api"
import type {
  RealtyCategoryConfig,
  RealtyFilters,
  RealtyFiltersUpdatePayload,
  RealtySearchSettings,
} from "@/lib/realty-types"
import { HugeiconsIcon } from "@hugeicons/react"
import { FloppyDiskIcon } from "@hugeicons/core-free-icons"

const WEEKDAYS = [
  { key: "mon", label: "Понедельник" },
  { key: "tue", label: "Вторник" },
  { key: "wed", label: "Среда" },
  { key: "thu", label: "Четверг" },
  { key: "fri", label: "Пятница" },
  { key: "sat", label: "Суббота" },
  { key: "sun", label: "Воскресенье" },
] as const

type MonitorDraft = Pick<
  RealtySearchSettings,
  | "limit"
  | "fetch_for_yesterday"
  | "nedvigimost_type"
  | "schedule_times"
  | "active_weekdays"
  | "recipient_emails"
  | "email_send_enabled"
>

type FiltersDraft = Pick<
  RealtyFilters,
  | "price_min"
  | "price_max"
  | "torgi_enabled"
  | "torgi_region_codes"
  | "torgi_transaction_type"
  | "categories"
>

function parseCsv(value: string): string[] {
  return value
    .split(",")
    .map((v) => v.trim())
    .filter(Boolean)
}

function isLandCategory(cat: RealtyCategoryConfig) {
  return cat.id === 5 || cat.name.toLowerCase().includes("земель")
}

function toMonitorDraft(settings: RealtySearchSettings): MonitorDraft {
  return {
    limit: settings.limit,
    fetch_for_yesterday: settings.fetch_for_yesterday,
    nedvigimost_type: settings.nedvigimost_type,
    schedule_times: settings.schedule_times,
    active_weekdays: settings.active_weekdays,
    recipient_emails: settings.recipient_emails,
    email_send_enabled: Boolean(settings.email_send_enabled),
  }
}

function toFiltersDraft(filters: RealtyFilters): FiltersDraft {
  return {
    price_min: filters.price_min,
    price_max: filters.price_max,
    torgi_enabled: filters.torgi_enabled,
    torgi_region_codes: filters.torgi_region_codes,
    torgi_transaction_type: filters.torgi_transaction_type,
    categories: filters.categories,
  }
}

function toFiltersUpdatePayload(
  draft: FiltersDraft,
  monitor: MonitorDraft
): RealtyFiltersUpdatePayload {
  return {
    price_min: draft.price_min,
    price_max: draft.price_max,
    ai_enabled: false,
    ai_min_score: 0,
    ai_system_prompt: null,
    ai_user_prompt_template: null,
    torgi_enabled: draft.torgi_enabled,
    torgi_region_codes: draft.torgi_region_codes,
    torgi_transaction_type: draft.torgi_transaction_type,
    torgi_ai_system_prompt: null,
    torgi_ai_sale_prompt_template: null,
    torgi_ai_rent_prompt_template: null,
    schedule_times: monitor.schedule_times,
    active_weekdays: monitor.active_weekdays,
    recipient_emails: monitor.recipient_emails,
    email_send_enabled: monitor.email_send_enabled,
  }
}

function isValidTime(value: string) {
  return /^([01]\d|2[0-3]):[0-5]\d$/.test(value)
}

function hasInvalidEmails(values: string[]) {
  return values.some((email) => !email.includes("@"))
}

export function MapsSettings() {
  const [baseSearch, setBaseSearch] = React.useState<RealtySearchSettings | null>(null)
  const [monitorDraft, setMonitorDraft] = React.useState<MonitorDraft | null>(null)
  const [filtersDraft, setFiltersDraft] = React.useState<FiltersDraft | null>(null)

  const [monitorInitialJson, setMonitorInitialJson] = React.useState("")
  const [filtersInitialJson, setFiltersInitialJson] = React.useState("")

  const [loading, setLoading] = React.useState(true)
  const [savingMonitor, setSavingMonitor] = React.useState(false)
  const [savingFilters, setSavingFilters] = React.useState(false)

  const [recipientDraft, setRecipientDraft] = React.useState("")
  const [scheduleDraft, setScheduleDraft] = React.useState("")

  const load = React.useCallback(async () => {
    setLoading(true)
    try {
      const [search, filters] = await Promise.all([getRealtySearchSettings(), getRealtyFilters()])

      const monitor = toMonitorDraft(search)
      const filtersState = toFiltersDraft(filters)

      setBaseSearch(search)
      setMonitorDraft(monitor)
      setFiltersDraft(filtersState)

      setMonitorInitialJson(JSON.stringify(monitor))
      setFiltersInitialJson(JSON.stringify(filtersState))
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Не удалось загрузить настройки карт")
    } finally {
      setLoading(false)
    }
  }, [])

  React.useEffect(() => {
    void load()
  }, [load])

  const monitorDirty = monitorDraft ? JSON.stringify(monitorDraft) !== monitorInitialJson : false
  const filtersDirty = filtersDraft ? JSON.stringify(filtersDraft) !== filtersInitialJson : false

  const visibleCategories = React.useMemo(
    () => (filtersDraft?.categories ?? []).filter((cat) => !isLandCategory(cat)),
    [filtersDraft]
  )
  const hiddenLandCount = (filtersDraft?.categories ?? []).length - visibleCategories.length

  const saveMonitor = async () => {
    if (!baseSearch || !monitorDraft) return
    if (!monitorDraft.schedule_times.every(isValidTime)) {
      toast.error("Проверьте формат времени запуска", { description: "Используйте формат ЧЧ:ММ" })
      return
    }
    if (hasInvalidEmails(monitorDraft.recipient_emails)) {
      toast.error("Проверьте список email получателей")
      return
    }
    setSavingMonitor(true)
    try {
      const result = await updateRealtySearchSettings({ ...baseSearch, ...monitorDraft })
      setBaseSearch(result.settings)
      await load()
      toast.success("Секция «Мониторинг» сохранена")
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Не удалось сохранить мониторинг")
    } finally {
      setSavingMonitor(false)
    }
  }

  const saveFilters = async () => {
    if (!baseSearch || !filtersDraft || !monitorDraft) return
    setSavingFilters(true)
    try {
      // Категории сохраняются через /settings/search.
      await updateRealtySearchSettings({
        ...baseSearch,
        ...monitorDraft,
        categories: filtersDraft.categories,
        ai_enabled: false,
        ai_min_score: 0,
        ai_system_prompt: null,
        ai_user_prompt_template: null,
        torgi_ai_system_prompt: null,
        torgi_ai_sale_prompt_template: null,
        torgi_ai_rent_prompt_template: null,
      })
      // Прочие фильтры (price/torgi) сохраняются через /settings/filters.
      await updateRealtyFilters(toFiltersUpdatePayload(filtersDraft, monitorDraft))
      await load()
      toast.success("Секция «Фильтры объектов» сохранена")
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Не удалось сохранить фильтры")
    } finally {
      setSavingFilters(false)
    }
  }

  if (loading || !monitorDraft || !filtersDraft) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Карты (объявления)</CardTitle>
          <CardDescription>Загрузка настроек...</CardDescription>
        </CardHeader>
      </Card>
    )
  }

  return (
    <Tabs defaultValue="monitoring" className="space-y-4">
      <TabsList className="grid w-full grid-cols-1 gap-2 sm:grid-cols-2">
        <TabsTrigger value="monitoring">Мониторинг</TabsTrigger>
        <TabsTrigger value="filters">Фильтры объектов</TabsTrigger>
      </TabsList>

      <TabsContent value="monitoring" className="space-y-6">
        <Card>
          <CardHeader className="flex flex-row items-start justify-between gap-4 space-y-0">
            <div className="space-y-1">
              <CardTitle>Сбор и расписание</CardTitle>
              <CardDescription>
                Объем выборки, дни/время запуска. Основной канал — веб-карта; email опционален.
              </CardDescription>
            </div>
            <div className="flex items-center gap-2">
              <Badge variant={monitorDirty ? "secondary" : "outline"}>{monitorDirty ? "Есть изменения" : "Без изменений"}</Badge>
              <Button type="button" onClick={() => void saveMonitor()} disabled={!monitorDirty || savingMonitor} className="gap-2">
                <HugeiconsIcon icon={FloppyDiskIcon} strokeWidth={2} className="size-4" />
                {savingMonitor ? "Сохранение..." : "Сохранить мониторинг"}
              </Button>
            </div>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div className="space-y-2">
                <Label htmlFor="maps-limit">Максимум объявлений за прогон</Label>
                <Input
                  id="maps-limit"
                  type="number"
                  min={1}
                  value={monitorDraft.limit}
                  onChange={(e) =>
                    setMonitorDraft((prev) => (prev ? { ...prev, limit: Math.max(1, Number(e.target.value || 1)) } : prev))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label>Тип недвижимости (код API)</Label>
                <div className="flex items-center gap-2">
                  <Checkbox
                    id="maps-all-types"
                    checked={monitorDraft.nedvigimost_type === null}
                    onCheckedChange={(v) =>
                      setMonitorDraft((prev) =>
                        prev
                          ? {
                              ...prev,
                              nedvigimost_type: Boolean(v) ? null : prev.nedvigimost_type ?? 1,
                            }
                          : prev
                      )
                    }
                  />
                  <label htmlFor="maps-all-types" className="text-sm leading-none">
                    Все типы
                  </label>
                </div>
                <Input
                  type="number"
                  placeholder="Например: 1"
                  value={monitorDraft.nedvigimost_type ?? ""}
                  disabled={monitorDraft.nedvigimost_type === null}
                  onChange={(e) =>
                    setMonitorDraft((prev) =>
                      prev
                        ? {
                            ...prev,
                            nedvigimost_type: e.target.value.trim() === "" ? null : Number(e.target.value),
                          }
                        : prev
                    )
                  }
                />
              </div>
              <div className="space-y-2">
                <Label>Период выборки</Label>
                <div className="flex items-center gap-2 pt-2">
                  <Checkbox
                    id="maps-yesterday"
                    checked={monitorDraft.fetch_for_yesterday}
                    onCheckedChange={(v) =>
                      setMonitorDraft((prev) => (prev ? { ...prev, fetch_for_yesterday: Boolean(v) } : prev))
                    }
                  />
                  <label htmlFor="maps-yesterday" className="text-sm leading-none">
                    Брать объявления за вчера
                  </label>
                </div>
              </div>
            </div>

            <div className="space-y-2">
              <Label>Дни недели</Label>
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {WEEKDAYS.map((d) => (
                  <label key={d.key} className="flex items-center gap-2 text-sm">
                    <Checkbox
                      checked={monitorDraft.active_weekdays.includes(d.key)}
                      onCheckedChange={(checked) =>
                        setMonitorDraft((prev) =>
                          prev
                            ? {
                                ...prev,
                                active_weekdays: checked
                                  ? [...new Set([...prev.active_weekdays, d.key])]
                                  : prev.active_weekdays.filter((value) => value !== d.key),
                              }
                            : prev
                        )
                      }
                    />
                    {d.label}
                  </label>
                ))}
              </div>
            </div>

            <div className="space-y-2">
              <Label>Время запуска</Label>
              <div className="flex flex-wrap gap-2">
                <Input
                  className="max-w-[8rem]"
                  placeholder="08:30"
                  value={scheduleDraft}
                  onChange={(e) => setScheduleDraft(e.target.value)}
                />
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    const value = scheduleDraft.trim()
                    if (!value) return
                    if (!isValidTime(value)) {
                      toast.error("Неверный формат времени", { description: "Используйте ЧЧ:ММ" })
                      return
                    }
                    setMonitorDraft((prev) =>
                      prev ? { ...prev, schedule_times: [...new Set([...prev.schedule_times, value])] } : prev
                    )
                    setScheduleDraft("")
                  }}
                >
                  Добавить время
                </Button>
              </div>
              <Input
                placeholder="Например: 08:30, 20:00"
                value={monitorDraft.schedule_times.join(", ")}
                onChange={(e) =>
                  setMonitorDraft((prev) => (prev ? { ...prev, schedule_times: parseCsv(e.target.value) } : prev))
                }
              />
              <p className="text-xs text-muted-foreground">Формат ЧЧ:ММ, несколько значений через запятую.</p>
            </div>

            <div className="flex items-start gap-3 rounded-lg border p-3">
              <Checkbox
                id="maps-email-enabled"
                checked={monitorDraft.email_send_enabled}
                onCheckedChange={(v) =>
                  setMonitorDraft((prev) => (prev ? { ...prev, email_send_enabled: Boolean(v) } : prev))
                }
              />
              <div className="space-y-1">
                <label htmlFor="maps-email-enabled" className="text-sm font-medium leading-none">
                  Отправлять email-дайджесты
                </label>
                <p className="text-xs text-muted-foreground">
                  По умолчанию выключено. Каталог и карта на сайте — основной канал; письма дублируют отчёт.
                </p>
              </div>
            </div>

            <div className="space-y-2">
              <Label>Получатели отчетов</Label>
              <div className="flex flex-wrap gap-2">
                <Input
                  className="min-w-[200px] flex-1"
                  type="email"
                  placeholder="email@example.com"
                  value={recipientDraft}
                  onChange={(e) => setRecipientDraft(e.target.value)}
                  disabled={!monitorDraft.email_send_enabled}
                />
                <Button
                  type="button"
                  variant="outline"
                  disabled={!monitorDraft.email_send_enabled}
                  onClick={() => {
                    const email = recipientDraft.trim()
                    if (!email) return
                    setMonitorDraft((prev) =>
                      prev ? { ...prev, recipient_emails: [...new Set([...prev.recipient_emails, email])] } : prev
                    )
                    setRecipientDraft("")
                  }}
                >
                  Добавить
                </Button>
              </div>
              <Input
                placeholder="user1@mail.com, user2@mail.com"
                value={monitorDraft.recipient_emails.join(", ")}
                disabled={!monitorDraft.email_send_enabled}
                onChange={(e) =>
                  setMonitorDraft((prev) => (prev ? { ...prev, recipient_emails: parseCsv(e.target.value) } : prev))
                }
              />
            </div>
          </CardContent>
        </Card>

        <MapsRunsPanel />
      </TabsContent>

      <TabsContent value="filters" className="space-y-6">
        <Card>
          <CardHeader className="flex flex-row items-start justify-between gap-4 space-y-0">
            <div className="space-y-1">
              <CardTitle>Фильтры объектов</CardTitle>
              <CardDescription>Цена, категории и исключения по коммерческим объектам.</CardDescription>
            </div>
            <div className="flex items-center gap-2">
              <Badge variant={filtersDirty ? "secondary" : "outline"}>{filtersDirty ? "Есть изменения" : "Без изменений"}</Badge>
              <Button type="button" onClick={() => void saveFilters()} disabled={!filtersDirty || savingFilters} className="gap-2">
                <HugeiconsIcon icon={FloppyDiskIcon} strokeWidth={2} className="size-4" />
                {savingFilters ? "Сохранение..." : "Сохранить фильтры"}
              </Button>
            </div>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div className="space-y-2">
                <Label>Цена от (руб.)</Label>
                <Input
                  type="number"
                  value={filtersDraft.price_min ?? ""}
                  onChange={(e) =>
                    setFiltersDraft((prev) =>
                      prev
                        ? {
                            ...prev,
                            price_min: e.target.value === "" ? null : Number(e.target.value),
                          }
                        : prev
                    )
                  }
                />
              </div>
              <div className="space-y-2">
                <Label>Цена до (руб.)</Label>
                <Input
                  type="number"
                  value={filtersDraft.price_max ?? ""}
                  onChange={(e) =>
                    setFiltersDraft((prev) =>
                      prev
                        ? {
                            ...prev,
                            price_max: e.target.value === "" ? null : Number(e.target.value),
                          }
                        : prev
                    )
                  }
                />
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <label className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={Boolean(filtersDraft.torgi_enabled)}
                  onCheckedChange={(checked) =>
                    setFiltersDraft((prev) => (prev ? { ...prev, torgi_enabled: Boolean(checked) } : prev))
                  }
                />
                Включить torgi мониторинг
              </label>
              <div className="space-y-2">
                <Label>Регионы torgi (коды)</Label>
                <Input
                  placeholder="79,78"
                  value={filtersDraft.torgi_region_codes ?? ""}
                  onChange={(e) =>
                    setFiltersDraft((prev) => (prev ? { ...prev, torgi_region_codes: e.target.value || null } : prev))
                  }
                />
              </div>
            </div>

            <div className="space-y-2">
              <Label>Тип сделки torgi</Label>
              <div className="flex gap-2">
                {(["all", "sale", "rent"] as const).map((type) => (
                  <Button
                    key={type}
                    type="button"
                    variant={filtersDraft.torgi_transaction_type === type ? "default" : "outline"}
                    size="sm"
                    onClick={() =>
                      setFiltersDraft((prev) => (prev ? { ...prev, torgi_transaction_type: type } : prev))
                    }
                  >
                    {type}
                  </Button>
                ))}
              </div>
            </div>

            {hiddenLandCount > 0 ? (
              <div className="rounded-lg border border-border/60 bg-muted/30 p-3 text-sm text-muted-foreground">
                Категории типа «земля» скрыты из редактирования в новом интерфейсе карты.
              </div>
            ) : null}

            <div className="space-y-4">
              {visibleCategories.map((cat) => (
                <div key={cat.id} className="rounded-xl border border-border/60 bg-card/40 p-4 space-y-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">{cat.name}</span>
                    <Badge variant="outline" className="font-mono text-xs">
                      id {cat.id}
                    </Badge>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    <div className="space-y-1">
                      <Label>Площадь от (м²)</Label>
                      <Input
                        type="number"
                        value={cat.square_min ?? ""}
                        onChange={(e) =>
                          setFiltersDraft((prev) => {
                            if (!prev) return prev
                            return {
                              ...prev,
                              categories: prev.categories.map((item) =>
                                item.id === cat.id
                                  ? { ...item, square_min: e.target.value === "" ? null : Number(e.target.value) }
                                  : item
                              ),
                            }
                          })
                        }
                      />
                    </div>
                    <div className="space-y-1">
                      <Label>Площадь до (м²)</Label>
                      <Input
                        type="number"
                        value={cat.square_max ?? ""}
                        onChange={(e) =>
                          setFiltersDraft((prev) => {
                            if (!prev) return prev
                            return {
                              ...prev,
                              categories: prev.categories.map((item) =>
                                item.id === cat.id
                                  ? { ...item, square_max: e.target.value === "" ? null : Number(e.target.value) }
                                  : item
                              ),
                            }
                          })
                        }
                      />
                    </div>
                    <div className="space-y-1">
                      <Label>Цвет на карте</Label>
                      <Input
                        value={cat.color}
                        onChange={(e) =>
                          setFiltersDraft((prev) => {
                            if (!prev) return prev
                            return {
                              ...prev,
                              categories: prev.categories.map((item) =>
                                item.id === cat.id ? { ...item, color: e.target.value } : item
                              ),
                            }
                          })
                        }
                      />
                    </div>
                  </div>
                  <div className="space-y-1">
                    <Label>Исключить по ключевым словам</Label>
                    <Input
                      placeholder="Слова через запятую"
                      value={cat.exclude_keywords.join(", ")}
                      onChange={(e) =>
                        setFiltersDraft((prev) => {
                          if (!prev) return prev
                          return {
                            ...prev,
                            categories: prev.categories.map((item) =>
                              item.id === cat.id ? { ...item, exclude_keywords: parseCsv(e.target.value) } : item
                            ),
                          }
                        })
                      }
                    />
                  </div>
                  <div className="space-y-1">
                    <Label>Исключить по типу здания</Label>
                    <Input
                      placeholder="Типы через запятую"
                      value={cat.exclude_building_types.join(", ")}
                      onChange={(e) =>
                        setFiltersDraft((prev) => {
                          if (!prev) return prev
                          return {
                            ...prev,
                            categories: prev.categories.map((item) =>
                              item.id === cat.id ? { ...item, exclude_building_types: parseCsv(e.target.value) } : item
                            ),
                          }
                        })
                      }
                    />
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </TabsContent>
    </Tabs>
  )
}
