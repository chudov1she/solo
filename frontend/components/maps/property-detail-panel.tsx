"use client"

import * as React from "react"
import { Area, AreaChart, CartesianGrid, XAxis, YAxis } from "recharts"
import { LinkSquare02Icon } from "@hugeicons/core-free-icons"
import { HugeiconsIcon } from "@hugeicons/react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@/components/ui/chart"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import type { RealtyPropertyDetail } from "@/lib/realty-types"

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

function formatChartDay(iso: string) {
  try {
    const normalized = /([zZ]|[+-]\d{2}:\d{2})$/.test(iso) ? iso : `${iso}+03:00`
    return new Date(normalized).toLocaleDateString("ru-RU", {
      day: "2-digit",
      month: "short",
      timeZone: "Europe/Moscow",
    })
  } catch {
    return iso.slice(0, 10)
  }
}

function sourceLabel(sources: string[]) {
  const set = new Set(sources)
  if (set.has("ads") && set.has("torgi")) return "Объявления + Торги"
  if (set.has("torgi")) return "Торги"
  if (set.has("ads")) return "Объявления"
  return sources.join(", ") || "—"
}

function isTorgi(sources: string[]) {
  return sources.includes("torgi")
}

const chartConfig = {
  price: { label: "Цена", color: "hsl(199 89% 48%)" },
} satisfies ChartConfig

export function PropertyDetailPanel({
  detail,
  loading,
}: {
  detail: RealtyPropertyDetail | null
  loading?: boolean
}) {
  if (loading) {
    return <div className="p-4 text-sm text-muted-foreground sm:p-6">Загрузка…</div>
  }
  if (!detail) {
    return <div className="p-4 text-sm text-muted-foreground sm:p-6">Объект не найден</div>
  }

  const chartData = (detail.price_history || [])
    .filter((row) => row.price != null)
    .map((row) => ({
      day: formatChartDay(row.observed_at),
      price: row.price as number,
      full: formatDt(row.observed_at),
    }))

  const title = (detail.current_title || detail.address || "").trim()
  const address = (detail.address || "").trim()
  const showAddress = Boolean(address && title && address !== title)
  const sources = detail.sources || []
  const torgi = isTorgi(sources)

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
      {detail.current_image_url ? (
        <div className="relative aspect-[16/10] w-full shrink-0 bg-muted sm:aspect-[16/9]">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={detail.current_image_url}
            alt={title}
            className="absolute inset-0 h-full w-full object-cover"
          />
        </div>
      ) : (
        <div className="flex h-16 shrink-0 items-center justify-center border-b bg-muted/40 text-xs text-muted-foreground sm:h-20">
          Нет фото
        </div>
      )}

      <div className="space-y-4 p-4 pb-8 sm:space-y-5 sm:p-6">
        <div className="space-y-2">
          <div className="text-2xl font-semibold tracking-tight">
            {formatPrice(detail.current_price)}
          </div>
          <h3 className="font-heading text-base font-medium leading-snug">{title || "Без названия"}</h3>
          <p className="text-sm text-muted-foreground">
            {[
              showAddress ? address : null,
              detail.area ? `${detail.area} м²` : null,
              detail.city || null,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
          <div className="flex flex-wrap gap-2 pt-1">
            <Badge variant="secondary">{sourceLabel(sources)}</Badge>
            {detail.category_name ? <Badge variant="outline">{detail.category_name}</Badge> : null}
            {detail.transaction_type === "sale" ? (
              <Badge variant="outline">Продажа</Badge>
            ) : detail.transaction_type === "rent" ? (
              <Badge variant="outline">Аренда</Badge>
            ) : detail.transaction_type ? (
              <Badge variant="outline">{detail.transaction_type}</Badge>
            ) : null}
            {detail.lot_code ? (
              <Badge variant="outline" className="max-w-full truncate font-mono text-[10px]">
                {detail.lot_code}
              </Badge>
            ) : null}
          </div>
        </div>

        {detail.current_url ? (
          <Button asChild variant="outline" className="w-full gap-2">
            <a href={detail.current_url} target="_blank" rel="noreferrer">
              <HugeiconsIcon icon={LinkSquare02Icon} strokeWidth={2} className="size-4" />
              {torgi ? "Открыть лот на torgi.gov.ru" : "Открыть объявление"}
            </a>
          </Button>
        ) : null}

        {detail.description ? (
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-muted-foreground">
            {detail.description}
          </p>
        ) : null}

        <div className="space-y-3">
          <div className="font-medium">История цены</div>
          {chartData.length > 1 ? (
            <ChartContainer config={chartConfig} className="aspect-auto h-40 w-full sm:h-44">
              <AreaChart data={chartData} margin={{ left: 4, right: 8, top: 8, bottom: 0 }}>
                <defs>
                  <linearGradient id="fillPrice" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="var(--color-price)" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="var(--color-price)" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid vertical={false} />
                <XAxis dataKey="day" tickLine={false} axisLine={false} minTickGap={24} />
                <YAxis
                  width={56}
                  tickLine={false}
                  axisLine={false}
                  tickFormatter={(v) =>
                    new Intl.NumberFormat("ru-RU", {
                      notation: "compact",
                      maximumFractionDigits: 1,
                    }).format(Number(v))
                  }
                />
                <ChartTooltip
                  content={
                    <ChartTooltipContent
                      labelFormatter={(_, payload) => String(payload?.[0]?.payload?.full ?? "")}
                      formatter={(value) => formatPrice(Number(value))}
                    />
                  }
                />
                <Area
                  type="monotone"
                  dataKey="price"
                  stroke="var(--color-price)"
                  fill="url(#fillPrice)"
                  strokeWidth={2}
                />
              </AreaChart>
            </ChartContainer>
          ) : null}

          {detail.price_history?.length ? (
            <div className="overflow-hidden rounded-lg border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Дата</TableHead>
                    <TableHead>Цена</TableHead>
                    <TableHead>Источник</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {[...detail.price_history].reverse().map((row) => (
                    <TableRow key={row.id}>
                      <TableCell className="whitespace-nowrap text-xs">
                        {formatDt(row.observed_at)}
                      </TableCell>
                      <TableCell className="whitespace-nowrap text-xs">
                        {formatPrice(row.price)}
                      </TableCell>
                      <TableCell className="text-xs">{row.source}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">Пока нет наблюдений цены.</p>
          )}
        </div>

        <p className="text-xs text-muted-foreground">
          В каталоге с {formatDt(detail.first_seen_at)} · обновлено {formatDt(detail.last_seen_at)}
        </p>
      </div>
    </div>
  )
}
