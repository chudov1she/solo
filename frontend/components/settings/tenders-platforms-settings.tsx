"use client"

import * as React from "react"
import { toast } from "sonner"

import { listPlatforms, patchPlatform } from "@/lib/tenders-admin-api"
import type { PlatformRow } from "@/lib/tenders-types"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Separator } from "@/components/ui/separator"
import { HugeiconsIcon } from "@hugeicons/react"
import { FloppyDiskIcon } from "@hugeicons/core-free-icons"

type PlatformChanges = {
  enabled: boolean
  days_back: number
}

function groupByDepth(rows: PlatformRow[]): [number, PlatformRow[]][] {
  const m = new Map<number, PlatformRow[]>()
  for (const p of rows) {
    const d = p.days_back
    if (!m.has(d)) {
      m.set(d, [])
    }
    m.get(d)!.push(p)
  }
  for (const list of m.values()) {
    list.sort((a, b) => a.code.localeCompare(b.code))
  }
  return [...m.entries()].sort((a, b) => a[0] - b[0])
}

export function TendersPlatformsSettings() {
  const [platforms, setPlatforms] = React.useState<PlatformRow[]>([])
  const [changes, setChanges] = React.useState<Record<string, PlatformChanges>>({})
  const [loading, setLoading] = React.useState(true)
  const [saving, setSaving] = React.useState(false)

  const load = React.useCallback(async () => {
    setLoading(true)
    try {
      const data = await listPlatforms()
      setPlatforms(data)
      setChanges({})
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Не удалось загрузить площадки")
    } finally {
      setLoading(false)
    }
  }, [])

  React.useEffect(() => {
    void load()
  }, [load])

  const updatePlatform = (code: string, updates: Partial<PlatformChanges>) => {
    const platform = platforms.find((p) => p.code === code)
    if (!platform) return

    const current = changes[code] || { enabled: platform.enabled, days_back: platform.days_back }
    setChanges((prev) => ({
      ...prev,
      [code]: { ...current, ...updates },
    }))
  }

  const hasChanges = React.useMemo(() => {
    return Object.keys(changes).some((code) => {
      const platform = platforms.find((p) => p.code === code)
      if (!platform) return false
      const change = changes[code]
      return change.enabled !== platform.enabled || change.days_back !== platform.days_back
    })
  }, [changes, platforms])

  const saveAll = async () => {
    setSaving(true)
    const toUpdate = Object.entries(changes).filter(([code, change]) => {
      const platform = platforms.find((p) => p.code === code)
      if (!platform) return false
      return change.enabled !== platform.enabled || change.days_back !== platform.days_back
    })

    if (toUpdate.length === 0) {
      toast.info("Нет изменений для сохранения")
      setSaving(false)
      return
    }

    try {
      const promises = toUpdate.map(([code, change]) =>
        patchPlatform(code, { enabled: change.enabled, days_back: change.days_back })
      )
      
      await Promise.all(promises)
      await load()
      toast.success(`Сохранено ${toUpdate.length} ${toUpdate.length === 1 ? "площадка" : "площадок"}`)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка сохранения")
    } finally {
      setSaving(false)
    }
  }

  const groups = React.useMemo(() => groupByDepth(platforms), [platforms])

  const getPlatformState = (code: string): PlatformChanges => {
    const platform = platforms.find((p) => p.code === code)!
    return changes[code] || { enabled: platform.enabled, days_back: platform.days_back }
  }

  return (
    <Card>
      <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <CardTitle>Площадки для сбора</CardTitle>
          <CardDescription>
            Выберите, с каких площадок собирать тендеры и за сколько дней назад
          </CardDescription>
        </div>
        <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading} className="w-full sm:w-auto">
          Обновить
        </Button>
      </CardHeader>
      <CardContent className="space-y-4">
        {loading ? (
          <Skeleton className="h-64 w-full" />
        ) : (
          <>
            <div className="space-y-3">
              {groups.map(([depth, rows]) => (
                <Card key={depth} className="shadow-none">
                  <CardHeader className="py-3">
                    <CardTitle className="text-base">
                      За <span className="tabular-nums">{depth}</span> {depth === 1 ? "день" : "дней"}
                      <span className="text-muted-foreground ml-2 text-sm font-normal">
                        {rows.length} {rows.length === 1 ? "площадка" : "площадок"}
                      </span>
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="pt-0">
                    <div className="max-h-[min(480px,60vh)] overflow-auto rounded-md border">
                      <div className="min-w-[560px]">
                        <Table>
                        <TableHeader>
                          <TableRow>
                            <TableHead className="w-12">Вкл</TableHead>
                            <TableHead>Код</TableHead>
                            <TableHead>Название</TableHead>
                            <TableHead className="w-28">Дней</TableHead>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {rows.map((p) => {
                            const state = getPlatformState(p.code)
                            return (
                              <TableRow key={p.code}>
                                <TableCell>
                                  <Checkbox
                                    checked={state.enabled}
                                    onCheckedChange={(c) =>
                                      updatePlatform(p.code, { enabled: Boolean(c) })
                                    }
                                  />
                                </TableCell>
                                <TableCell className="font-mono text-xs">{p.code}</TableCell>
                                <TableCell className="max-w-[220px] truncate text-sm">
                                  {p.display_name}
                                </TableCell>
                                <TableCell>
                                  <Input
                                    className="h-8 w-20"
                                    type="number"
                                    min={0}
                                    max={365}
                                    value={state.days_back}
                                    onChange={(e) =>
                                      updatePlatform(p.code, {
                                        days_back: Math.min(365, Math.max(0, Number(e.target.value) || 0)),
                                      })
                                    }
                                  />
                                </TableCell>
                              </TableRow>
                            )
                          })}
                        </TableBody>
                        </Table>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>

            <Separator />

            <Button
              className="w-full gap-2 sm:w-auto"
              onClick={() => void saveAll()}
              disabled={!hasChanges || saving}
            >
              <HugeiconsIcon icon={FloppyDiskIcon} className="size-4" />
              {saving ? "Сохранение…" : "Сохранить изменения"}
            </Button>
          </>
        )}
      </CardContent>
    </Card>
  )
}
