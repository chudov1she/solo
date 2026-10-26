"use client"

import * as React from "react"
import dynamic from "next/dynamic"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Drawer, DrawerContent, DrawerDescription, DrawerFooter, DrawerHeader, DrawerTitle } from "@/components/ui/drawer"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { MapsObjectsTable } from "@/components/maps/maps-objects-table"
import { PropertyDetailPanel } from "@/components/maps/property-detail-panel"
import { useIsMobile } from "@/hooks/use-mobile"
import {
  downloadRealtyObjectsExcel,
  getRealtyObject,
  listRealtyObjects,
} from "@/lib/realty-api"
import type { RealtyObjectsQuery, RealtyProperty, RealtyPropertyDetail } from "@/lib/realty-types"
import { HugeiconsIcon } from "@hugeicons/react"
import {
  AuctionIcon,
  Cancel01Icon,
  Layers01Icon,
  LeftToRightListBulletIcon,
  MapsIcon,
  Search01Icon,
  Settings02Icon,
  Store01Icon,
} from "@hugeicons/core-free-icons"
import { cn } from "@/lib/utils"

type IconSvg = typeof Search01Icon

const ObjectsMap = dynamic(
  () => import("@/components/maps/objects-map").then((m) => m.ObjectsMap),
  { ssr: false, loading: () => <div className="absolute inset-0 bg-slate-950" /> }
)

type SourceFilter = "all" | "ads" | "torgi"
type ViewMode = "table" | "map"

const TABLE_PAGE_SIZE = 50

function mskISODate(offsetDays = 0) {
  const now = new Date()
  const formatter = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/Moscow",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  })
  const todayStr = formatter.format(now)
  if (offsetDays === 0) return todayStr
  const [y, m, d] = todayStr.split("-").map(Number)
  const utc = Date.UTC(y, m - 1, d + offsetDays)
  return formatter.format(new Date(utc))
}

const TOOLBAR_H = "h-10"

function chipClass(active?: boolean) {
  return cn(
    "pointer-events-auto inline-flex h-10 items-center gap-1.5 rounded-xl border bg-background/95 px-3 text-sm shadow-lg backdrop-blur supports-[backdrop-filter]:bg-background/85",
    active && "border-foreground/20"
  )
}

function Segmented<T extends string>({
  value,
  options,
  onChange,
  className,
}: {
  value: T
  options: readonly { value: T; label: string; icon?: IconSvg }[]
  onChange: (value: T) => void
  className?: string
}) {
  return (
    <div className={cn(chipClass(), "gap-1 p-1", className)}>
      {options.map((opt) => (
        <button
          key={opt.value}
          type="button"
          onClick={() => onChange(opt.value)}
          aria-label={opt.label}
          title={opt.label}
          className={cn(
            "inline-flex h-full items-center gap-1.5 rounded-lg px-2.5 text-sm font-medium transition-colors sm:px-3",
            value === opt.value
              ? "bg-foreground text-background shadow-sm"
              : "text-muted-foreground hover:text-foreground"
          )}
        >
          {opt.icon ? (
            <HugeiconsIcon icon={opt.icon} strokeWidth={2} className="size-3.5 shrink-0" />
          ) : null}
          <span className={opt.icon ? "hidden sm:inline" : undefined}>{opt.label}</span>
        </button>
      ))}
    </div>
  )
}

function SearchField({
  value,
  onChange,
  placeholder = "Поиск…",
}: {
  value: string
  onChange: (v: string) => void
  placeholder?: string
}) {
  return (
    <div className={cn(chipClass(), "min-w-[12rem] flex-1 gap-2 px-2.5 sm:min-w-[16rem] sm:max-w-xs")}>
      <HugeiconsIcon
        icon={Search01Icon}
        strokeWidth={2}
        className="size-4 shrink-0 text-muted-foreground"
      />
      <Input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="h-8 flex-1 border-0 bg-transparent px-0 text-sm shadow-none focus-visible:ring-0"
        aria-label="Поиск объектов"
      />
      {value ? (
        <button
          type="button"
          className="inline-flex size-6 shrink-0 items-center justify-center rounded-md text-muted-foreground hover:text-foreground"
          onClick={() => onChange("")}
          aria-label="Очистить поиск"
        >
          <HugeiconsIcon icon={Cancel01Icon} strokeWidth={2} className="size-3.5" />
        </button>
      ) : null}
    </div>
  )
}

function DateRangeFields({
  dateFrom,
  dateTo,
  today,
  onFrom,
  onTo,
  stacked,
}: {
  dateFrom: string
  dateTo: string
  today: string
  onFrom: (v: string) => void
  onTo: (v: string) => void
  stacked?: boolean
}) {
  return (
    <div className={cn(stacked ? "grid gap-3" : "flex flex-wrap items-center gap-1.5")}>
      <div className={cn(stacked && "grid gap-1.5")}>
        {stacked ? <Label htmlFor="maps-date-from">С</Label> : null}
        <Input
          id="maps-date-from"
          type="date"
          className={cn(
            stacked
              ? "h-10"
              : "h-8 w-[9.5rem] border-0 bg-transparent px-1 text-sm shadow-none focus-visible:ring-0"
          )}
          value={dateFrom}
          max={dateTo || today}
          onChange={(e) => onFrom(e.target.value)}
        />
      </div>
      {!stacked ? <span className="text-muted-foreground">—</span> : null}
      <div className={cn(stacked && "grid gap-1.5")}>
        {stacked ? <Label htmlFor="maps-date-to">По</Label> : null}
        <Input
          id="maps-date-to"
          type="date"
          className={cn(
            stacked
              ? "h-10"
              : "h-8 w-[9.5rem] border-0 bg-transparent px-1 text-sm shadow-none focus-visible:ring-0"
          )}
          value={dateTo}
          min={dateFrom || undefined}
          max={today}
          onChange={(e) => onTo(e.target.value)}
        />
      </div>
    </div>
  )
}

function SourceFields({
  source,
  onChange,
}: {
  source: SourceFilter
  onChange: (v: SourceFilter) => void
}) {
  return (
    <div className="grid gap-1.5">
      <Label>Источник</Label>
      <div className="flex flex-wrap gap-2">
        {(
          [
            ["all", "Все", Layers01Icon],
            ["ads", "Объявления", Store01Icon],
            ["torgi", "Торги", AuctionIcon],
          ] as const
        ).map(([value, label, icon]) => (
          <Button
            key={value}
            type="button"
            size="sm"
            variant={source === value ? "default" : "outline"}
            onClick={() => onChange(value)}
            className="gap-1.5"
          >
            <HugeiconsIcon icon={icon} strokeWidth={2} className="size-3.5" />
            {label}
          </Button>
        ))}
      </div>
    </div>
  )
}

export function MapsWorkspace({
  exportOpen: exportOpenProp,
  onExportOpenChange,
}: {
  exportOpen?: boolean
  onExportOpenChange?: (open: boolean) => void
} = {}) {
  const isMobile = useIsMobile()
  const [viewMode, setViewMode] = React.useState<ViewMode>("table")
  const [source, setSource] = React.useState<SourceFilter>("all")
  const [dateFrom, setDateFrom] = React.useState(() => mskISODate(-1))
  const [dateTo, setDateTo] = React.useState(() => mskISODate(0))
  const [searchInput, setSearchInput] = React.useState("")
  const [search, setSearch] = React.useState("")
  const [items, setItems] = React.useState<RealtyProperty[]>([])
  const [total, setTotal] = React.useState(0)
  const [loading, setLoading] = React.useState(true)
  const [loadingMore, setLoadingMore] = React.useState(false)
  const [exportOpenInternal, setExportOpenInternal] = React.useState(false)
  const exportOpen = exportOpenProp ?? exportOpenInternal
  const setExportOpen = onExportOpenChange ?? setExportOpenInternal
  const [filtersOpen, setFiltersOpen] = React.useState(false)
  const [exportSource, setExportSource] = React.useState<SourceFilter>("all")
  const [exportFrom, setExportFrom] = React.useState(() => mskISODate(-1))
  const [exportTo, setExportTo] = React.useState(() => mskISODate(0))
  const [exporting, setExporting] = React.useState(false)
  const [selectedId, setSelectedId] = React.useState<number | null>(null)
  const [detail, setDetail] = React.useState<RealtyPropertyDetail | null>(null)
  const [detailLoading, setDetailLoading] = React.useState(false)
  const loadMoreLock = React.useRef(false)

  React.useEffect(() => {
    const timer = window.setTimeout(() => {
      setSearch(searchInput.trim())
    }, 350)
    return () => window.clearTimeout(timer)
  }, [searchInput])

  const baseQuery = React.useMemo<RealtyObjectsQuery>(() => {
    return {
      source,
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
      with_coords: viewMode === "map",
      search: search || undefined,
    }
  }, [source, dateFrom, dateTo, viewMode, search])

  const hasMore = viewMode === "table" && items.length < total

  const loadObjects = React.useCallback(async () => {
    setLoading(true)
    loadMoreLock.current = false
    try {
      const page = await listRealtyObjects({
        ...baseQuery,
        ...(viewMode === "table" ? { limit: TABLE_PAGE_SIZE, offset: 0 } : {}),
      })
      setItems(page.items)
      setTotal(page.total)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Не удалось загрузить объекты")
    } finally {
      setLoading(false)
    }
  }, [baseQuery, viewMode])

  const loadMore = React.useCallback(async () => {
    if (viewMode !== "table" || loading || loadingMore || loadMoreLock.current) return
    if (items.length >= total) return
    loadMoreLock.current = true
    setLoadingMore(true)
    try {
      const page = await listRealtyObjects({
        ...baseQuery,
        limit: TABLE_PAGE_SIZE,
        offset: items.length,
      })
      setItems((prev) => {
        const seen = new Set(prev.map((p) => p.id))
        const next = page.items.filter((p) => !seen.has(p.id))
        return next.length ? [...prev, ...next] : prev
      })
      setTotal(page.total)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Не удалось подгрузить объекты")
    } finally {
      setLoadingMore(false)
      loadMoreLock.current = false
    }
  }, [baseQuery, items.length, loading, loadingMore, total, viewMode])

  React.useEffect(() => {
    void loadObjects()
  }, [loadObjects])

  React.useEffect(() => {
    if (selectedId == null) {
      setDetail(null)
      return
    }
    let cancelled = false
    setDetailLoading(true)
    ;(async () => {
      try {
        const data = await getRealtyObject(selectedId)
        if (!cancelled) setDetail(data)
      } catch (error) {
        if (!cancelled) {
          toast.error(error instanceof Error ? error.message : "Не удалось открыть объект")
          setSelectedId(null)
        }
      } finally {
        if (!cancelled) setDetailLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [selectedId])

  React.useEffect(() => {
    if (!exportOpen) return
    setExportSource(source)
    setExportFrom(dateFrom)
    setExportTo(dateTo)
  }, [exportOpen, source, dateFrom, dateTo])

  const handleExport = async () => {
    setExporting(true)
    try {
      await downloadRealtyObjectsExcel({
        source: exportSource,
        date_from: exportFrom || undefined,
        date_to: exportTo || undefined,
        search: search || undefined,
      })
      toast.success("Excel скачан")
      setExportOpen(false)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Не удалось выгрузить Excel")
    } finally {
      setExporting(false)
    }
  }

  const drawerOpen = selectedId != null
  const today = mskISODate(0)

  const exportForm = (
    <div className="grid gap-4 px-4 sm:px-0">
      <SourceFields source={exportSource} onChange={setExportSource} />
      <DateRangeFields
        dateFrom={exportFrom}
        dateTo={exportTo}
        today={today}
        onFrom={setExportFrom}
        onTo={setExportTo}
        stacked
      />
      <p className="text-xs text-muted-foreground">
        Выгрузка не меняет фильтры на карте — параметры только для файла.
      </p>
    </div>
  )

  const filtersForm = (
    <div className="grid gap-4 px-4">
      <SourceFields source={source} onChange={setSource} />
      <DateRangeFields
        dateFrom={dateFrom}
        dateTo={dateTo}
        today={today}
        onFrom={setDateFrom}
        onTo={setDateTo}
        stacked
      />
    </div>
  )

  return (
    <div className="relative h-full min-h-0 w-full flex-1 overflow-hidden bg-background">
      {viewMode === "map" ? (
        <ObjectsMap items={items} selectedId={selectedId} onSelect={setSelectedId} />
      ) : (
        <MapsObjectsTable
          items={items}
          selectedId={selectedId}
          loading={loading}
          loadingMore={loadingMore}
          hasMore={hasMore}
          onLoadMore={loadMore}
          onSelect={setSelectedId}
        />
      )}

      <div className="pointer-events-none absolute inset-x-0 top-0 z-20 flex flex-col gap-2 p-2 sm:p-3 md:p-4">
        <div className="flex flex-wrap items-center gap-2">
          <Segmented
            value={viewMode}
            onChange={setViewMode}
            options={[
              { value: "table", label: "Таблица", icon: LeftToRightListBulletIcon },
              { value: "map", label: "Карта", icon: MapsIcon },
            ]}
          />

          {!isMobile ? (
            <Segmented
              value={source}
              onChange={setSource}
              options={[
                { value: "all", label: "Все", icon: Layers01Icon },
                { value: "ads", label: "Объявления", icon: Store01Icon },
                { value: "torgi", label: "Торги", icon: AuctionIcon },
              ]}
            />
          ) : null}

          <SearchField
            value={searchInput}
            onChange={setSearchInput}
            placeholder="Адрес, город, лот…"
          />

          {!isMobile ? (
            <div className={chipClass()}>
              <DateRangeFields
                dateFrom={dateFrom}
                dateTo={dateTo}
                today={today}
                onFrom={setDateFrom}
                onTo={setDateTo}
              />
            </div>
          ) : null}

          <div className={chipClass()}>
            <span className="whitespace-nowrap text-muted-foreground">
              {loading ? "Загрузка…" : `${total}`}
              <span className="hidden sm:inline"> объектов</span>
            </span>
          </div>

          {isMobile ? (
            <div className="ml-auto flex flex-wrap items-center gap-2">
              <Button
                type="button"
                size="lg"
                variant="outline"
                className={cn(chipClass(), "rounded-xl px-3")}
                onClick={() => setFiltersOpen(true)}
              >
                <HugeiconsIcon icon={Settings02Icon} strokeWidth={2} className="size-4" />
                Фильтры
              </Button>
            </div>
          ) : null}
        </div>
      </div>

      {viewMode === "map" ? (
        <div
          className={cn(
            chipClass(),
            "pointer-events-none absolute bottom-[calc(5.5rem+env(safe-area-inset-bottom))] left-2 z-20 w-fit gap-3 text-[11px] text-muted-foreground md:bottom-4 md:left-4"
          )}
        >
          <span className="inline-flex items-center gap-1.5">
            <span className="size-2.5 rounded-full bg-sky-400" /> Объявления
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="size-2.5 rounded-full bg-orange-500" /> Торги
          </span>
        </div>
      ) : null}

      {isMobile ? (
        <Drawer open={filtersOpen} onOpenChange={setFiltersOpen}>
          <DrawerContent className="pb-[max(1rem,env(safe-area-inset-bottom))]">
            <DrawerHeader className="text-start">
              <DrawerTitle>Фильтры</DrawerTitle>
              <DrawerDescription>Источник и период для списка / карты</DrawerDescription>
            </DrawerHeader>
            {filtersForm}
            <DrawerFooter>
              <Button type="button" onClick={() => setFiltersOpen(false)}>
                Готово
              </Button>
            </DrawerFooter>
          </DrawerContent>
        </Drawer>
      ) : null}

      {isMobile ? (
        <Drawer open={exportOpen} onOpenChange={setExportOpen}>
          <DrawerContent className="pb-[max(1rem,env(safe-area-inset-bottom))]">
            <DrawerHeader className="text-start">
              <DrawerTitle>Выгрузка Excel</DrawerTitle>
              <DrawerDescription>Отдельные параметры только для файла</DrawerDescription>
            </DrawerHeader>
            {exportForm}
            <DrawerFooter>
              <Button type="button" onClick={() => void handleExport()} disabled={exporting}>
                {exporting ? "Скачивание…" : "Скачать Excel"}
              </Button>
              <Button type="button" variant="outline" onClick={() => setExportOpen(false)}>
                Отмена
              </Button>
            </DrawerFooter>
          </DrawerContent>
        </Drawer>
      ) : (
        <Dialog open={exportOpen} onOpenChange={setExportOpen}>
          <DialogContent className="sm:max-w-md">
            <DialogHeader>
              <DialogTitle>Выгрузка Excel</DialogTitle>
              <DialogDescription>Отдельные параметры только для файла</DialogDescription>
            </DialogHeader>
            {exportForm}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setExportOpen(false)}>
                Отмена
              </Button>
              <Button type="button" onClick={() => void handleExport()} disabled={exporting}>
                {exporting ? "Скачивание…" : "Скачать Excel"}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}

      {isMobile ? (
        <Drawer open={drawerOpen} onOpenChange={(open) => !open && setSelectedId(null)}>
          <DrawerContent className="flex !h-[min(88dvh,100svh)] min-h-0 max-h-[100svh] flex-col gap-0 overflow-hidden !p-0 pb-[env(safe-area-inset-bottom)]">
            <DrawerHeader className="shrink-0 border-b px-4 pb-3 pr-14 pt-3 text-start">
              <DrawerTitle className="text-base leading-tight">Карточка объекта</DrawerTitle>
              <DrawerDescription className="line-clamp-2 text-xs">
                {detail?.current_title || detail?.address || "Детали и история цены"}
              </DrawerDescription>
            </DrawerHeader>
            <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
              <PropertyDetailPanel detail={detail} loading={detailLoading} />
            </div>
          </DrawerContent>
        </Drawer>
      ) : (
        <Sheet modal={false} open={drawerOpen} onOpenChange={(open) => !open && setSelectedId(null)}>
          <SheetContent
            side="right"
            showOverlay={false}
            className="!w-[40vw] !max-w-[40vw] min-w-0 gap-0 border-l p-0 shadow-2xl"
          >
            <SheetHeader className="border-b p-4 text-start sm:p-6">
              <SheetTitle className="font-heading text-start">Карточка объекта</SheetTitle>
              <SheetDescription className="text-start">
                {detail?.current_title || detail?.address || "Детали и история цены"}
              </SheetDescription>
            </SheetHeader>
            <PropertyDetailPanel detail={detail} loading={detailLoading} />
          </SheetContent>
        </Sheet>
      )}
    </div>
  )
}
