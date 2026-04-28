"use client"

import * as React from "react"
import { Delete02Icon, Download01Icon, LinkSquare02Icon, Loading03Icon } from "@hugeicons/core-free-icons"
import { HugeiconsIcon } from "@hugeicons/react"
import { toast } from "sonner"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { CardFooter } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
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
import type { ParseRunRow, RunPlatformStat, RunItem, RunLogEntry } from "@/lib/tenders-types"
import {
  getRunExportDownloadHref,
  getRunPlatformStats,
  getRunItems,
  getRunLogs,
  listPlatforms,
} from "@/lib/tenders-admin-api"
import { TenderRunStatusBadge } from "@/components/tenders/tender-run-status-badge"
import { useTendersWebSocket } from "@/hooks/use-tenders-ws"
import { useIsMobile } from "@/hooks/use-mobile"
import { cn } from "@/lib/utils"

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
      second: "2-digit",
      timeZone: "Europe/Moscow",
    })
  } catch {
    return iso
  }
}

function logTone(entry: RunLogEntry): string {
  if (entry.level === "error") return "text-destructive"
  if (entry.level === "warning") return "text-amber-700 dark:text-amber-400"
  return "text-muted-foreground"
}

/** Подписи regex-веток как в backend KEY_TO_RU / коротко для строки */
const REGEX_BRANCH_LABEL: Record<string, string> = {
  valuation: "Оценка",
  market_research: "Исследования рынка",
  business_finance: "Бизнес и финмодели",
}

function ruRegexVerdict(status: string): string {
  if (status === "yes") return "да"
  if (status === "maybe") return "возможно"
  if (status === "no") return "нет"
  return status
}

/** Число 0–1 из пайплайна — уверенность классификатора в вердикте по категории, не «релевантность закупки теме». */
function regexClassifierConfidenceHint(status: string, confidence: number): string {
  const pct = Math.round(Number(confidence) * 100)
  if (status === "no") {
    return `уверенность в вердикте «нет»: ${pct}% (не про «попадание в тему», а про уверенный отказ regex по этой ветке)`
  }
  if (status === "maybe") {
    return `уверенность в вердикте «возможно»: ${pct}%`
  }
  if (status === "yes") {
    return `уверенность в вердикте «да»: ${pct}%`
  }
  return `метрика классификатора: ${pct}%`
}

function regexConfidenceShortLabel(status: string): string {
  if (status === "no") return "увер.«нет»"
  if (status === "maybe") return "увер.«возможно»"
  if (status === "yes") return "увер.«да»"
  return "метрика"
}

function categoryBadgeLabel(item: RunItem): string | null {
  const k = item.selection_category_key?.trim()
  if (item.category?.trim()) return item.category.trim()
  if (!k) return null
  return REGEX_BRANCH_LABEL[k] ?? k
}

export type TenderRunDetailPanelProps = {
  run: ParseRunRow
  /** Увеличивается родителем для перезагрузки данных панели без F5 */
  reloadNonce?: number
  onDelete: () => void
  showFooterActions?: boolean
}

export function TenderRunDetailPanel({
  run,
  reloadNonce = 0,
  onDelete,
  showFooterActions = true,
}: TenderRunDetailPanelProps) {
  const ITEMS_PAGE_SIZE = 50
  const isMobile = useIsMobile()
  const [platformStats, setPlatformStats] = React.useState<RunPlatformStat[]>([])
  const [items, setItems] = React.useState<RunItem[]>([])
  const [itemsTotal, setItemsTotal] = React.useState(0)
  const [itemsOffset, setItemsOffset] = React.useState(0)
  const [loadingMoreItems, setLoadingMoreItems] = React.useState(false)
  const [logs, setLogs] = React.useState<RunLogEntry[]>([])
  const [loadingStats, setLoadingStats] = React.useState(true)
  const [loadingItems, setLoadingItems] = React.useState(true)
  const [loadingLogs, setLoadingLogs] = React.useState(true)
  const itemsLoadMoreRef = React.useRef<HTMLDivElement | null>(null)
  const [activeTab, setActiveTab] = React.useState<"platforms" | "items" | "logs">("platforms")

  // Фильтры для тендеров
  const [searchQuery, setSearchQuery] = React.useState("")
  const [filterPlatform, setFilterPlatform] = React.useState<string>("all")
  const [filterDecision, setFilterDecision] = React.useState<string>("all") // all | passed | rejected

  const [debouncedSearch, setDebouncedSearch] = React.useState("")
  React.useEffect(() => {
    const t = window.setTimeout(() => setDebouncedSearch(searchQuery.trim()), 300)
    return () => window.clearTimeout(t)
  }, [searchQuery])

  const [platformLabelByCode, setPlatformLabelByCode] = React.useState<Record<string, string>>({})
  React.useEffect(() => {
    let cancelled = false
    void listPlatforms()
      .then((pls) => {
        if (cancelled) return
        const m: Record<string, string> = {}
        for (const p of pls) {
          m[p.code] = (p.display_name ?? "").trim() || p.code
        }
        setPlatformLabelByCode(m)
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [])

  const [liveRun, setLiveRun] = React.useState(run)
  React.useEffect(() => {
    setLiveRun(run)
  }, [run])

  const itemsQueryBase = React.useMemo(
    () => ({
      search: debouncedSearch || undefined,
      platform: filterPlatform !== "all" ? filterPlatform : undefined,
      selected:
        filterDecision === "passed" ? "passed" : filterDecision === "rejected" ? "rejected" : "all",
      sort: "selected_first" as const,
    }),
    [debouncedSearch, filterPlatform, filterDecision],
  )

  const fetchItemsPage = React.useCallback(
    async (offset: number, replace: boolean) => {
      const data = await getRunItems(run.id, {
        limit: ITEMS_PAGE_SIZE,
        offset,
        ...itemsQueryBase,
      })
      setItems((prev) => (replace ? data.items : [...prev, ...data.items]))
      setItemsTotal(data.total)
      setItemsOffset(offset + data.items.length)
    },
    [run.id, itemsQueryBase],
  )

  React.useEffect(() => {
    let cancelled = false
    ;(async () => {
      setLoadingStats(true)
      setLoadingLogs(true)
      try {
        const [stats, logsData] = await Promise.all([
          getRunPlatformStats(run.id),
          getRunLogs(run.id, 500),
        ])
        if (!cancelled) {
          setPlatformStats(stats)
          setLogs(logsData.reverse())
        }
      } catch (e) {
        if (!cancelled) {
          toast.error(e instanceof Error ? e.message : "Ошибка загрузки деталей")
        }
      } finally {
        if (!cancelled) {
          setLoadingStats(false)
          setLoadingLogs(false)
        }
      }
    })()
    return () => {
      cancelled = true
    }
  }, [run.id, reloadNonce])

  React.useEffect(() => {
    let cancelled = false
    ;(async () => {
      setLoadingItems(true)
      try {
        await fetchItemsPage(0, true)
      } catch (e) {
        if (!cancelled) {
          toast.error(e instanceof Error ? e.message : "Ошибка загрузки тендеров")
        }
      } finally {
        if (!cancelled) {
          setLoadingItems(false)
        }
      }
    })()
    return () => {
      cancelled = true
    }
  }, [run.id, reloadNonce, fetchItemsPage])

  // WebSocket с автоматическим переподключением
  const handleWsMessage = React.useCallback(
    (data: any) => {
      if (data.type === "parse_log" && data.run_id === run.id) {
        const newLog: RunLogEntry = {
          id: Date.now(),
          level: data.level || "info",
          message: data.message || "",
          stage: data.stage || null,
          platform_code: data.platform_code || null,
          created_at: new Date().toISOString(),
        }
        setLogs((prev) => [...prev, newLog])
      }

      if (data.type === "run_update" && data.run_id === run.id) {
        setLiveRun((prev) => ({
          ...prev,
          status: typeof data.status === "string" ? data.status : prev.status,
          total_found: typeof data.total_found === "number" ? data.total_found : prev.total_found,
          total_filtered: typeof data.total_filtered === "number" ? data.total_filtered : prev.total_filtered,
        }))
        const st = data.status as string | undefined
        if (st === "success" || st === "failed") {
          void Promise.all([
            getRunPlatformStats(run.id)
              .then(setPlatformStats)
              .catch(() => {}),
            fetchItemsPage(0, true).catch(() => {}),
          ])
        }
      }
    },
    [run.id, fetchItemsPage],
  )

  useTendersWebSocket(handleWsMessage)

  const handleLoadMoreItems = React.useCallback(async () => {
    if (loadingItems || loadingMoreItems) return
    if (itemsOffset >= itemsTotal) return
    setLoadingMoreItems(true)
    try {
      await fetchItemsPage(itemsOffset, false)
    } finally {
      setLoadingMoreItems(false)
    }
  }, [itemsOffset, itemsTotal, loadingItems, loadingMoreItems, fetchItemsPage])

  React.useEffect(() => {
    if (activeTab !== "items") return
    const node = itemsLoadMoreRef.current
    if (!node) return
    const observer = new IntersectionObserver(
      (entries) => {
        const first = entries[0]
        if (!first?.isIntersecting) return
        void handleLoadMoreItems()
      },
      { rootMargin: "120px" }
    )
    observer.observe(node)
    return () => observer.disconnect()
  }, [activeTab, handleLoadMoreItems])

  const progress =
    liveRun.total_found > 0
      ? Math.round((liveRun.total_filtered / Math.max(1, liveRun.total_found)) * 100)
      : liveRun.status === "running"
        ? 5
        : 0

  const platforms = React.useMemo(
    () => platformStats.map((s) => s.platform_code).sort(),
    [platformStats],
  )

  const formatMoney = React.useCallback((value: number | null, display: string | null) => {
    if (display && display.trim()) return display
    if (value === null || Number.isNaN(value)) return "—"
    return new Intl.NumberFormat("ru-RU").format(value)
  }, [])

  return (
    <div
      className={cn(
        "flex min-h-0 flex-col",
        isMobile ? "h-auto" : "h-full",
      )}
    >
      <div
        className={cn(
          "min-h-0 flex-1 space-y-4",
          isMobile ? "space-y-3 px-0 pt-1 pb-24" : "overflow-y-auto overscroll-contain p-4 pb-24 md:p-6 md:pb-24",
        )}
      >
        <div className="space-y-2">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0 flex-1 space-y-1">
              <h2 className="font-heading text-base font-medium leading-tight sm:text-lg">Прогон #{run.id}</h2>
              <p className="text-xs text-muted-foreground">
                {run.task_id ? `Задача #${run.task_id}` : run.trigger_type}
              </p>
            </div>
            <div
              className={cn(
                "flex shrink-0 flex-wrap items-center gap-2",
                isMobile && "w-full justify-start",
              )}
            >
              <TenderRunStatusBadge status={liveRun.status} />
            </div>
          </div>

          <div className="space-y-1.5">
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>Прогресс отбора</span>
              <span>{progress}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
              <div
                className="h-full rounded-full bg-primary transition-[width] duration-300"
                style={{ width: `${Math.min(100, Math.max(0, progress))}%` }}
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2 text-center text-xs sm:grid-cols-2">
            <div className="rounded-2xl border border-border/60 bg-muted/30 px-2 py-2">
              <div className="text-muted-foreground">Найдено</div>
              <div className="text-base font-medium tabular-nums">{liveRun.total_found}</div>
            </div>
            <div className="rounded-2xl border border-border/60 bg-muted/30 px-2 py-2">
              <div className="text-muted-foreground">Отобрано</div>
              <div className="text-base font-medium tabular-nums text-emerald-700 dark:text-emerald-400">
                {liveRun.total_filtered}
              </div>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
          <span>
            Старт (МСК): <span className="text-foreground">{formatDt(liveRun.started_at)}</span>
          </span>
          {liveRun.finished_at ? (
            <span>
              Завершён (МСК): <span className="text-foreground">{formatDt(liveRun.finished_at)}</span>
            </span>
          ) : null}
        </div>

        {liveRun.error_text ? (
          <p className="rounded-2xl border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
            {liveRun.error_text}
          </p>
        ) : null}

        <Separator />

        <Tabs value={activeTab} onValueChange={(v) => setActiveTab(v as typeof activeTab)} className="w-full gap-3">
          <TabsList className="h-auto w-full flex-nowrap justify-start gap-1 overflow-x-auto rounded-2xl p-1">
            <TabsTrigger value="platforms" className="rounded-xl px-3 py-1.5 text-xs">
              Площадки
              {platformStats.length > 0 ? (
                <span className="ms-1 rounded-full bg-muted px-1.5 py-0 text-[10px]">{platformStats.length}</span>
              ) : null}
            </TabsTrigger>
            <TabsTrigger value="items" className="rounded-xl px-3 py-1.5 text-xs">
              Тендеры
              {itemsTotal > 0 ? (
                <span className="ms-1 rounded-full bg-muted px-1.5 py-0 text-[10px]">{itemsTotal}</span>
              ) : null}
            </TabsTrigger>
            <TabsTrigger value="logs" className="rounded-xl px-3 py-1.5 text-xs">
              Журнал
              {logs.length > 0 ? (
                <span className="ms-1 rounded-full bg-muted px-1.5 py-0 text-[10px]">{logs.length}</span>
              ) : null}
            </TabsTrigger>
          </TabsList>

          <TabsContent value="platforms" className="mt-0">
            {loadingStats ? (
              <div className="flex items-center justify-center py-8">
                <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-6 animate-spin text-muted-foreground" />
              </div>
            ) : platformStats.length === 0 ? (
              <p className="text-center text-sm text-muted-foreground">Нет данных по площадкам</p>
            ) : (
              <div className="space-y-2">
                {platformStats.map((stat) => (
                  <div key={stat.platform_code} className="rounded-lg border bg-muted/20 p-3">
                    <div className="mb-0.5 text-sm font-medium">
                      {platformLabelByCode[stat.platform_code] ?? stat.platform_code}
                    </div>
                    <div className="mb-2 font-mono text-[10px] text-muted-foreground">{stat.platform_code}</div>
                    <div className="grid grid-cols-2 gap-2 text-xs">
                      <div>
                        <span className="text-muted-foreground">Найдено: </span>
                        <span className="font-medium tabular-nums">{stat.total_found}</span>
                      </div>
                      <div>
                        <span className="text-muted-foreground">Отобрано: </span>
                        <span className="font-medium tabular-nums text-emerald-700 dark:text-emerald-400">
                          {stat.total_filtered}
                        </span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </TabsContent>

          <TabsContent value="items" className="mt-0">
            {loadingItems ? (
              <div className="flex items-center justify-center py-8">
                <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-6 animate-spin text-muted-foreground" />
              </div>
            ) : (
              <div className="space-y-3">
                {/* Фильтры и поиск */}
                <div className="space-y-2 rounded-lg border bg-muted/20 p-3">
                  <div className="space-y-2">
                    <Label htmlFor="search-tender" className="text-xs">Поиск по названию</Label>
                    <Input
                      id="search-tender"
                      type="text"
                      placeholder="Введите текст..."
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      className="h-9"
                    />
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <div className="space-y-2">
                      <Label htmlFor="filter-platform" className="text-xs">Площадка</Label>
                      <Select value={filterPlatform} onValueChange={setFilterPlatform}>
                        <SelectTrigger id="filter-platform" className="h-9">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="all">Все площадки</SelectItem>
                          {platforms.map((p) => (
                            <SelectItem key={p} value={p}>
                              {platformLabelByCode[p] ?? p}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="filter-decision" className="text-xs">Статус</Label>
                      <Select value={filterDecision} onValueChange={setFilterDecision}>
                        <SelectTrigger id="filter-decision" className="h-9">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="all">Все тендеры</SelectItem>
                          <SelectItem value="passed">Отобраны (итог)</SelectItem>
                          <SelectItem value="rejected">Не отобраны</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>
                  </div>
                  <div className="flex items-center justify-between text-xs text-muted-foreground">
                    <span>
                      Показано: {items.length} из {itemsTotal}
                    </span>
                    {(searchQuery || filterPlatform !== "all" || filterDecision !== "all") && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="h-auto px-2 py-1 text-xs"
                        onClick={() => {
                          setSearchQuery("")
                          setFilterPlatform("all")
                          setFilterDecision("all")
                        }}
                      >
                        Сбросить
                      </Button>
                    )}
                  </div>
                </div>

                {/* Список тендеров */}
                {items.length === 0 ? (
                  <p className="text-center text-sm text-muted-foreground">
                    {itemsTotal === 0 && !debouncedSearch && filterPlatform === "all" && filterDecision === "all"
                      ? "В прогоне пока нет сохранённых тендеров"
                      : "Нет результатов по заданным фильтрам или поиску"}
                  </p>
                ) : (
                  <div className="space-y-2">
                    {items.map((item) => {
                      const platNice =
                        platformLabelByCode[item.platform_code] ?? item.platform_code
                      const catLbl = categoryBadgeLabel(item)
                      const rcList = item.regex_categories ?? []
                      const pricePassed = item.price_pass === true
                      const priceFailed = item.price_pass === false
                      const priceUnknown = item.price_pass === null || item.price_pass === undefined
                      const hasAnyLlm =
                        item.llm_decision != null ||
                        !!(item.llm_reason && item.llm_reason.trim())
                      return (
                      <div
                        key={item.id}
                        className={cn(
                          "rounded-lg border bg-card/40 text-sm",
                          isMobile ? "p-2.5" : "p-3",
                        )}
                      >
                        <div
                          className={cn(
                            "mb-2 flex gap-2",
                            isMobile ? "flex-col items-stretch" : "items-start justify-between",
                          )}
                        >
                          <div
                            className={cn(
                              "min-w-0 font-medium leading-snug text-foreground",
                              isMobile ? "text-[15px] [overflow-wrap:anywhere]" : "flex-1",
                            )}
                          >
                            {item.title}
                          </div>
                          <div
                            className={cn(
                              "flex flex-wrap gap-1.5",
                              isMobile ? "w-full justify-start" : "shrink-0 justify-end",
                            )}
                          >
                            {item.is_selected ?? item.passed_filter ? (
                              <Badge className="text-[10px]">Отобран</Badge>
                            ) : null}
                            {catLbl ? (
                              <Badge
                                variant="secondary"
                                className="max-w-full truncate text-[10px] sm:max-w-[220px]"
                                title={catLbl}
                              >
                                {catLbl}
                              </Badge>
                            ) : null}
                            <Badge
                              variant="outline"
                              className="max-w-full truncate text-[10px] sm:max-w-[200px] sm:text-xs"
                              title={platNice}
                            >
                              {platNice}
                            </Badge>
                          </div>
                        </div>
                        <div className="space-y-2 text-xs text-muted-foreground">
                          <div className="min-w-0 break-all">
                            ID: <span className="font-mono text-[11px]">{item.external_id}</span>
                          </div>
                          <div>Компания: <span className="text-foreground">{item.company || "—"}</span></div>
                          <div>Цена: <span className="text-foreground">{formatMoney(item.sum, item.price_display)}</span></div>
                          <div>Завершение: <span className="text-foreground">{item.date_to_display || "—"}</span></div>

                          <div
                            className={cn(
                              "rounded-md border border-border/60 bg-muted/15 py-2 text-[11px] leading-relaxed",
                              isMobile ? "px-2" : "px-2.5",
                            )}
                          >
                            <div className="mb-1 font-medium text-foreground">Отбор</div>
                            <ol className="list-inside list-decimal space-y-1.5 ps-0.5 marker:text-muted-foreground">
                              <li className="text-foreground">
                                <span className="text-muted-foreground">Цена:</span>{" "}
                                {priceUnknown ? (
                                  <span>нет данных в записи</span>
                                ) : (
                                  <>
                                    <Badge variant={pricePassed ? "default" : "destructive"} className="align-middle text-[10px]">
                                      {pricePassed ? "пройден" : "не пройден"}
                                    </Badge>
                                    {priceFailed && item.price_reason_detail ? (
                                      <span className="ms-1 text-muted-foreground">({item.price_reason_detail})</span>
                                    ) : null}
                                  </>
                                )}
                              </li>
                              <li className="text-foreground">
                                <span className="text-muted-foreground">
                                  <span className="inline sm:hidden">Regex:</span>
                                  <span className="hidden sm:inline">
                                    Regex (порядок: оценка → маркетинг → бизнес):
                                  </span>
                                </span>
                                {rcList.length > 0 ? (
                                  <>
                                    <ul className="mt-1 ms-0 list-none space-y-1 border-l border-border/70 pl-2 sm:ms-3">
                                      {rcList.map((r) => (
                                        <li key={r.category_key}>
                                          <span className="text-foreground">{REGEX_BRANCH_LABEL[r.category_key] ?? r.category_key}</span>
                                          {": "}
                                          <span className="tabular-nums">{ruRegexVerdict(r.status)}</span>
                                          {r.confidence != null ? (
                                            <span
                                              className="tabular-nums text-muted-foreground"
                                              title={regexClassifierConfidenceHint(r.status, Number(r.confidence))}
                                            >
                                              {" "}
                                              (
                                              <span className="text-[10px]">{regexConfidenceShortLabel(r.status)}</span>{" "}
                                              {Math.round(Number(r.confidence) * 100)}%)
                                            </span>
                                          ) : null}
                                        </li>
                                      ))}
                                    </ul>
                                    <p className="mt-1.5 hidden text-[10px] leading-snug text-muted-foreground md:block">
                                      Процент — уверенность regex-классификатора в статусе по строке (да / возможно / нет), а не
                                      «насколько закупка подходит под тему категории». У «нет» высокий процент обычно значит
                                      уверенный отказ по правилам этой ветки (например, не сработали positive-правила).
                                    </p>
                                  </>
                                ) : item.regex_status ? (
                                  <span className="ms-1">
                                    <Badge variant={item.regex_status.includes(":yes") ? "default" : "secondary"} className="text-[10px]">
                                      {item.regex_status}
                                    </Badge>
                                    {item.regex_confidence != null ? (
                                      <span className="tabular-nums ms-1">
                                        ({Math.round(item.regex_confidence * 100)}%)
                                      </span>
                                    ) : null}
                                  </span>
                                ) : (
                                  <span className="ms-1 text-muted-foreground">
                                    {priceFailed
                                      ? "не применялся (не прошли минимальную сумму и т.п.)"
                                      : "нет данных"}
                                  </span>
                                )}
                              </li>
                              <li className="text-foreground">
                                <span className="text-muted-foreground">LLM:</span>{" "}
                                {hasAnyLlm ? (
                                  <>
                                    {item.llm_decision != null ? (
                                      <Badge variant={item.llm_decision ? "default" : "secondary"} className="text-[10px]">
                                        {item.llm_decision ? "релевантно" : "не релевантно"}
                                      </Badge>
                                    ) : (
                                      <span className="text-muted-foreground">—</span>
                                    )}
                                    {item.llm_confidence != null ? (
                                      <span className="tabular-nums ms-1">
                                        ({(item.llm_confidence * 100).toFixed(0)}%)
                                      </span>
                                    ) : null}
                                    {item.llm_reason ? (
                                      <div className="mt-1 text-[11px] text-foreground">{item.llm_reason}</div>
                                    ) : null}
                                  </>
                                ) : (
                                  <span className="text-muted-foreground">
                                    {priceFailed || (rcList.length === 0 && !item.regex_status)
                                      ? "не вызывался"
                                      : "нет данных"}
                                  </span>
                                )}
                              </li>
                            </ol>
                          </div>

                          {item.primary_reason ? (
                            <div className="text-xs">
                              <span className="text-muted-foreground">Итог отсева: </span>
                              <span className="text-foreground">{item.primary_reason}</span>
                            </div>
                          ) : null}
                          {item.href ? (
                            <div className="pt-2">
                              <Button asChild type="button" size="sm" variant="default" className="w-full gap-1.5">
                                <a href={item.href} target="_blank" rel="noreferrer">
                                  <HugeiconsIcon icon={LinkSquare02Icon} strokeWidth={2} className="size-4" />
                                  Открыть тендер
                                </a>
                              </Button>
                            </div>
                          ) : null}
                        </div>
                      </div>
                    )
                  })}
                    <div ref={itemsLoadMoreRef} className="py-2 text-center text-xs text-muted-foreground">
                      {loadingMoreItems
                        ? "Загрузка еще…"
                        : itemsOffset < itemsTotal
                          ? "Прокрутите ниже для подгрузки"
                          : "Все тендеры загружены"}
                    </div>
                    {itemsOffset < itemsTotal ? (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        className="w-full"
                        disabled={loadingMoreItems}
                        onClick={() => void handleLoadMoreItems()}
                      >
                        {loadingMoreItems ? "Загрузка..." : "Загрузить еще"}
                      </Button>
                    ) : null}
                  </div>
                )}
              </div>
            )}
          </TabsContent>

          <TabsContent value="logs" className="mt-0">
            {loadingLogs ? (
              <div className="flex items-center justify-center py-8">
                <HugeiconsIcon icon={Loading03Icon} strokeWidth={2} className="size-6 animate-spin text-muted-foreground" />
              </div>
            ) : logs.length === 0 ? (
              <p className="text-sm text-muted-foreground">Событий пока нет.</p>
            ) : (
              <ul className="max-h-[min(420px,55vh)] space-y-2 overflow-y-auto pe-1 text-xs">
                {logs.map((entry, idx) => (
                  <li
                    key={`${entry.id}-${idx}`}
                    className={cn("rounded-2xl border border-border/50 bg-muted/10 px-3 py-2", logTone(entry))}
                  >
                    <div className="flex flex-wrap justify-between gap-1 text-[10px] uppercase tracking-wide opacity-80">
                      <span>{formatDt(entry.created_at)}</span>
                      {entry.stage ? <span>{entry.stage}</span> : null}
                      {entry.platform_code ? <span className="font-mono">{entry.platform_code}</span> : null}
                    </div>
                    <p className="mt-1 whitespace-pre-wrap break-words">{entry.message}</p>
                  </li>
                ))}
              </ul>
            )}
          </TabsContent>
        </Tabs>
      </div>
      {showFooterActions ? (
        <CardFooter className="sticky bottom-0 z-20 border-t bg-background/95 px-3 pt-2 pb-[calc(env(safe-area-inset-bottom,0px)+0.5rem)] backdrop-blur supports-[backdrop-filter]:bg-background/80">
          <div className="flex w-full items-center gap-2 px-0">
            <Button variant="outline" size="sm" className="h-9 flex-1" asChild>
              <a
                href={getRunExportDownloadHref(run.id)}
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
              onClick={onDelete}
              title="Удалить прогон"
              aria-label="Удалить прогон"
            >
              <HugeiconsIcon icon={Delete02Icon} strokeWidth={2} className="size-4" />
            </Button>
          </div>
        </CardFooter>
      ) : null}
    </div>
  )
}
