"use client"

import type { ParseRunRow } from "@/lib/tenders-types"
import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"

function statusBadgeClass(status: string) {
  switch (status) {
    case "running":
    case "processing":
      return "bg-sky-600/15 text-sky-800 dark:text-sky-200 border-sky-500/30"
    case "success":
    case "completed":
      return "bg-emerald-600/15 text-emerald-800 dark:text-emerald-200 border-emerald-500/30"
    case "failed":
      return "bg-destructive/15 text-destructive border-destructive/30"
    case "queued":
    case "pending":
      return "bg-amber-600/15 text-amber-900 dark:text-amber-100 border-amber-500/30"
    default:
      return ""
  }
}

/** Русская подпись статуса прогона (совпадает с бейджами в таблице тендеров). */
export function parseRunStatusLabelRu(status: string): string {
  switch (status) {
    case "running":
    case "processing":
      return "В работе"
    case "success":
    case "completed":
      return "Успешно"
    case "failed":
      return "Ошибка"
    case "queued":
    case "pending":
      return "Ожидание"
    default:
      return status
  }
}

export function TenderRunStatusBadge({ 
  status, 
  className 
}: { 
  status: string
  className?: string 
}) {
  return (
    <Badge variant="outline" className={cn("font-normal", statusBadgeClass(status), className)}>
      {parseRunStatusLabelRu(status)}
    </Badge>
  )
}
