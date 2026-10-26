"use client"

import * as React from "react"
import { LinkSquare02Icon } from "@hugeicons/core-free-icons"
import { HugeiconsIcon } from "@hugeicons/react"

import { Badge } from "@/components/ui/badge"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { useIsMobile } from "@/hooks/use-mobile"
import type { RealtyProperty } from "@/lib/realty-types"
import { cn } from "@/lib/utils"

function formatPrice(value: number | null | undefined) {
  if (value == null) return "—"
  return new Intl.NumberFormat("ru-RU", {
    style: "currency",
    currency: "RUB",
    maximumFractionDigits: 0,
  }).format(value)
}

function formatDt(iso: string | null | undefined) {
  if (!iso) return "—"
  try {
    const normalized = /([zZ]|[+-]\d{2}:\d{2})$/.test(iso) ? iso : `${iso}+03:00`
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

function sourceKind(sources: string[]): "ads" | "torgi" | "both" | "unknown" {
  const set = new Set(sources)
  const hasAds = set.has("ads")
  const hasTorgi = set.has("torgi")
  if (hasAds && hasTorgi) return "both"
  if (hasTorgi) return "torgi"
  if (hasAds) return "ads"
  return "unknown"
}

function SourceBadge({ sources }: { sources: string[] }) {
  const kind = sourceKind(sources)
  if (kind === "torgi") {
    return <Badge className="bg-orange-500/15 text-orange-700 dark:text-orange-300">Торги</Badge>
  }
  if (kind === "both") {
    return (
      <span className="inline-flex flex-wrap gap-1">
        <Badge className="bg-sky-500/15 text-sky-700 dark:text-sky-300">Объявления</Badge>
        <Badge className="bg-orange-500/15 text-orange-700 dark:text-orange-300">Торги</Badge>
      </span>
    )
  }
  if (kind === "ads") {
    return <Badge className="bg-sky-500/15 text-sky-700 dark:text-sky-300">Объявления</Badge>
  }
  return <Badge variant="outline">—</Badge>
}

function Thumb({ url }: { url?: string | null }) {
  return (
    <div className="size-12 shrink-0 overflow-hidden rounded-md bg-muted sm:size-10">
      {url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={url} alt="" className="h-full w-full object-cover" />
      ) : null}
    </div>
  )
}

export function MapsObjectsTable({
  items,
  selectedId,
  loading,
  loadingMore,
  hasMore,
  onLoadMore,
  onSelect,
}: {
  items: RealtyProperty[]
  selectedId: number | null
  loading?: boolean
  loadingMore?: boolean
  hasMore?: boolean
  onLoadMore?: () => void
  onSelect: (id: number) => void
}) {
  const isMobile = useIsMobile()
  const scrollRef = React.useRef<HTMLDivElement | null>(null)
  const sentinelRef = React.useRef<HTMLDivElement | null>(null)

  React.useEffect(() => {
    if (!hasMore || !onLoadMore) return
    const root = scrollRef.current
    const node = sentinelRef.current
    if (!root || !node) return
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) onLoadMore()
      },
      { root, rootMargin: "320px 0px", threshold: 0 }
    )
    observer.observe(node)
    return () => observer.disconnect()
  }, [hasMore, onLoadMore, items.length, isMobile])

  const footer = (
    <div ref={sentinelRef} className="px-2 py-4 text-center text-xs text-muted-foreground">
      {loadingMore ? "Подгружаем…" : hasMore ? "Прокрутите ниже — ещё объекты" : null}
    </div>
  )

  if (isMobile) {
    return (
      <div
        ref={scrollRef}
        className="absolute inset-0 overflow-auto bg-background px-2 pb-[calc(5.75rem+env(safe-area-inset-bottom))] pt-[7.5rem]"
      >
        {loading && items.length === 0 ? (
          <div className="px-2 py-6 text-sm text-muted-foreground">Загрузка…</div>
        ) : null}
        {!loading && items.length === 0 ? (
          <div className="px-2 py-6 text-sm text-muted-foreground">
            Нет объектов по текущему фильтру
          </div>
        ) : null}
        <div className="flex flex-col gap-2">
          {items.map((item, index) => (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelect(item.id)}
              className={cn(
                "flex w-full gap-3 rounded-xl border bg-card p-3 text-left shadow-sm transition-colors",
                selectedId === item.id && "border-foreground/30 bg-muted/50"
              )}
            >
              <span className="w-6 shrink-0 pt-0.5 text-center text-xs tabular-nums text-muted-foreground">
                {index + 1}
              </span>
              <Thumb url={item.current_image_url} />
              <div className="min-w-0 flex-1 space-y-1.5">
                <div className="line-clamp-2 text-sm font-medium leading-snug">
                  {item.current_title || item.address}
                </div>
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
                  <span className="font-medium text-foreground">
                    {formatPrice(item.current_price)}
                  </span>
                  <span>{item.area ? `${item.area} м²` : "—"}</span>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <SourceBadge sources={item.sources || []} />
                  <span className="text-[11px] text-muted-foreground">
                    {item.city || "—"} · {formatDt(item.last_seen_at)}
                  </span>
                </div>
              </div>
              {item.current_url ? (
                <a
                  href={item.current_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex self-start p-1 text-muted-foreground hover:text-foreground"
                  onClick={(e) => e.stopPropagation()}
                  aria-label="Открыть объявление"
                >
                  <HugeiconsIcon icon={LinkSquare02Icon} strokeWidth={2} className="size-4" />
                </a>
              ) : null}
            </button>
          ))}
        </div>
        {items.length > 0 ? footer : null}
      </div>
    )
  }

  return (
    <div
      ref={scrollRef}
      className="absolute inset-0 overflow-auto bg-background p-3 pt-20 md:p-4 md:pt-20"
    >
      <div className="overflow-hidden rounded-xl border bg-card shadow-sm">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-12 text-center">№</TableHead>
              <TableHead className="w-14" />
              <TableHead>Адрес</TableHead>
              <TableHead>Площадь</TableHead>
              <TableHead>Цена</TableHead>
              <TableHead>Источник</TableHead>
              <TableHead>Город</TableHead>
              <TableHead>Обновлено</TableHead>
              <TableHead className="w-12" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading && items.length === 0 ? (
              <TableRow>
                <TableCell colSpan={9} className="text-muted-foreground">
                  Загрузка…
                </TableCell>
              </TableRow>
            ) : null}
            {!loading && items.length === 0 ? (
              <TableRow>
                <TableCell colSpan={9} className="text-muted-foreground">
                  Нет объектов по текущему фильтру
                </TableCell>
              </TableRow>
            ) : null}
            {items.map((item, index) => (
              <TableRow
                key={item.id}
                data-state={selectedId === item.id ? "selected" : undefined}
                className={cn("cursor-pointer", selectedId === item.id && "bg-muted/60")}
                onClick={() => onSelect(item.id)}
              >
                <TableCell className="text-center text-xs tabular-nums text-muted-foreground">
                  {index + 1}
                </TableCell>
                <TableCell className="p-2">
                  <Thumb url={item.current_image_url} />
                </TableCell>
                <TableCell className="max-w-[18rem]">
                  <div className="truncate font-medium">
                    {item.current_title || item.address}
                  </div>
                  {item.current_title ? (
                    <div className="truncate text-xs text-muted-foreground">{item.address}</div>
                  ) : null}
                </TableCell>
                <TableCell className="whitespace-nowrap">
                  {item.area ? `${item.area} м²` : "—"}
                </TableCell>
                <TableCell className="whitespace-nowrap">{formatPrice(item.current_price)}</TableCell>
                <TableCell>
                  <SourceBadge sources={item.sources || []} />
                </TableCell>
                <TableCell>{item.city || "—"}</TableCell>
                <TableCell className="whitespace-nowrap text-xs text-muted-foreground">
                  {formatDt(item.last_seen_at)}
                </TableCell>
                <TableCell>
                  {item.current_url ? (
                    <a
                      href={item.current_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex text-muted-foreground hover:text-foreground"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <HugeiconsIcon icon={LinkSquare02Icon} strokeWidth={2} className="size-4" />
                    </a>
                  ) : null}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {items.length > 0 ? footer : null}
      </div>
    </div>
  )
}
