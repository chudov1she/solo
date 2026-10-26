"use client"

import * as React from "react"
import { toast } from "sonner"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Drawer, DrawerContent, DrawerDescription, DrawerHeader, DrawerTitle } from "@/components/ui/drawer"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { useIsMobile } from "@/hooks/use-mobile"
import { getRealtyHealth, getRealtyRun, listRealtyRuns } from "@/lib/realty-api"
import type { RealtyHealth, RealtyRun } from "@/lib/realty-types"

function formatDt(iso: string | null | undefined) {
  if (!iso) return "—"
  try {
    const normalized = /([zZ]|[+-]\d{2}:\d{2})$/.test(iso) ? iso : `${iso}Z`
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

export function MapsRunsPanel() {
  const isMobile = useIsMobile()
  const [health, setHealth] = React.useState<RealtyHealth | null>(null)
  const [runs, setRuns] = React.useState<RealtyRun[]>([])
  const [selectedRun, setSelectedRun] = React.useState<RealtyRun | null>(null)
  const [loading, setLoading] = React.useState(true)
  const [refreshing, setRefreshing] = React.useState(false)

  const loadData = React.useCallback(async () => {
    const [healthRes, runsRes] = await Promise.allSettled([getRealtyHealth(), listRealtyRuns(50, 0)])
    if (healthRes.status === "fulfilled") setHealth(healthRes.value)
    if (runsRes.status === "fulfilled") setRuns(runsRes.value.items)
    if (healthRes.status === "rejected" || runsRes.status === "rejected") {
      toast.error("Не удалось загрузить историю прогонов")
    }
  }, [])

  React.useEffect(() => {
    ;(async () => {
      try {
        await loadData()
      } finally {
        setLoading(false)
      }
    })()
  }, [loadData])

  const openRunDetails = async (runId: number) => {
    try {
      setSelectedRun(await getRealtyRun(runId))
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Не удалось загрузить детали запуска")
    }
  }

  const detailsBlock = selectedRun ? (
    <div className="space-y-2 text-sm">
      <div>
        Статус: <strong>{selectedRun.status}</strong>
      </div>
      <div>Старт: {formatDt(selectedRun.started_at)}</div>
      <div>Финиш: {formatDt(selectedRun.finished_at)}</div>
      <div>Всего объявлений: {selectedRun.total_ads}</div>
      <div>После фильтра: {selectedRun.total_filtered_ads}</div>
      <div>Новых: {selectedRun.total_new_listings}</div>
      <div>Отчёты: {selectedRun.reports_generated ? "да" : "нет"}</div>
      <div>Письма отправлены: {selectedRun.emails_sent ? "да" : "нет"}</div>
      {selectedRun.error_message ? <div className="text-destructive">Ошибка: {selectedRun.error_message}</div> : null}
      {selectedRun.details?.length ? (
        <div className="mt-3 border-t pt-3">
          <div className="mb-1 font-medium text-foreground">По регионам</div>
          <ul className="space-y-1 text-xs text-muted-foreground">
            {selectedRun.details.map((row, i) => (
              <li key={`${row.region}-${row.city}-${i}`}>
                {row.region || "—"} / {row.city || "—"}: fetched {row.fetched_ads ?? 0}, filtered{" "}
                {row.filtered_ads ?? 0}, new {row.new_listings ?? 0}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  ) : null

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row items-start justify-between gap-4 space-y-0">
          <div className="space-y-1">
            <CardTitle>История прогонов</CardTitle>
            <CardDescription>
              Статус сервиса и последние запуски сбора. Каталог объектов — на странице «Карты».
            </CardDescription>
          </div>
          <Button
            type="button"
            variant="outline"
            disabled={refreshing || loading}
            onClick={async () => {
              setRefreshing(true)
              try {
                await loadData()
                toast.success("Обновлено")
              } finally {
                setRefreshing(false)
              }
            }}
          >
            {refreshing ? "Обновление…" : "Обновить"}
          </Button>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-2 text-sm">
            <Badge variant="outline">API: {health?.status ?? (loading ? "…" : "—")}</Badge>
            <Badge variant="outline">
              Scheduler: {health ? (health.scheduler_running ? "on" : "off") : loading ? "…" : "—"}
            </Badge>
            <Badge variant="outline">Jobs: {health?.jobs_count ?? "—"}</Badge>
          </div>

          <div className="overflow-x-auto rounded-lg border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>ID</TableHead>
                  <TableHead>Статус</TableHead>
                  <TableHead>Старт</TableHead>
                  <TableHead>Новых</TableHead>
                  <TableHead />
                </TableRow>
              </TableHeader>
              <TableBody>
                {runs.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={5} className="text-muted-foreground">
                      {loading ? "Загрузка…" : "Прогонов пока нет"}
                    </TableCell>
                  </TableRow>
                ) : (
                  runs.map((run) => (
                    <TableRow key={run.id}>
                      <TableCell>{run.id}</TableCell>
                      <TableCell>{run.status}</TableCell>
                      <TableCell>{formatDt(run.started_at)}</TableCell>
                      <TableCell>{run.total_new_listings}</TableCell>
                      <TableCell className="text-right">
                        <Button type="button" size="sm" variant="ghost" onClick={() => void openRunDetails(run.id)}>
                          Детали
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>

      {isMobile ? (
        <Drawer open={Boolean(selectedRun)} onOpenChange={(open) => !open && setSelectedRun(null)}>
          <DrawerContent>
            <DrawerHeader>
              <DrawerTitle>Прогон #{selectedRun?.id}</DrawerTitle>
              <DrawerDescription>Детали запуска сбора</DrawerDescription>
            </DrawerHeader>
            <div className="px-4 pb-6">{detailsBlock}</div>
          </DrawerContent>
        </Drawer>
      ) : (
        <Sheet open={Boolean(selectedRun)} onOpenChange={(open) => !open && setSelectedRun(null)}>
          <SheetContent>
            <SheetHeader>
              <SheetTitle>Прогон #{selectedRun?.id}</SheetTitle>
              <SheetDescription>Детали запуска сбора</SheetDescription>
            </SheetHeader>
            <div className="mt-4">{detailsBlock}</div>
          </SheetContent>
        </Sheet>
      )}
    </>
  )
}
