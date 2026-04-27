"use client"

import {
  Alert02Icon,
  CancelCircleIcon,
  CheckmarkCircle02Icon,
  Clock01Icon,
  HourglassIcon,
  PauseCircleIcon,
  WorkflowCircle03Icon,
} from "@hugeicons/core-free-icons"
import { HugeiconsIcon } from "@hugeicons/react"

import { Badge } from "@/components/ui/badge"
import type { NspdTaskStatus } from "@/lib/nspd-task-types"
import { cn } from "@/lib/utils"

const STATUS_LABELS_DETAIL: Record<NspdTaskStatus, string> = {
  pending: "В очереди",
  processing: "В работе",
  completed: "Завершена",
  warning: "Частично",
  failed: "Сбой",
  stopped: "Пауза",
}

const STATUS_LABELS_TABLE: Record<NspdTaskStatus, string> = {
  pending: "В очереди",
  processing: "В работе",
  completed: "Готово",
  warning: "Частично",
  failed: "Ошибка",
  stopped: "Пауза",
}

const STATUS_ICONS: Record<NspdTaskStatus, typeof Clock01Icon> = {
  pending: HourglassIcon,
  processing: WorkflowCircle03Icon,
  completed: CheckmarkCircle02Icon,
  warning: Alert02Icon,
  failed: CancelCircleIcon,
  stopped: PauseCircleIcon,
}

const STATUS_TONES: Record<NspdTaskStatus, string> = {
  pending:
    "border-amber-400/55 bg-amber-500/12 text-amber-950 dark:border-amber-500/45 dark:bg-amber-500/15 dark:text-amber-50",
  processing:
    "border-sky-500/50 bg-sky-500/12 text-sky-950 dark:border-sky-400/45 dark:bg-sky-500/15 dark:text-sky-50",
  completed:
    "border-emerald-500/55 bg-emerald-500/12 text-emerald-950 dark:border-emerald-500/45 dark:bg-emerald-500/14 dark:text-emerald-50",
  warning:
    "border-amber-600/60 bg-amber-500/18 text-amber-950 dark:border-amber-500/50 dark:bg-amber-500/12 dark:text-amber-100",
  failed: "border-destructive/60 bg-destructive/12 text-destructive dark:bg-destructive/18",
  stopped: "border-muted-foreground/45 bg-muted text-muted-foreground",
}

export type NspdStatusBadgeProps = {
  status: NspdTaskStatus
  /** Короткие подписи как в таблице реестра */
  compact?: boolean
  className?: string
}

export function NspdStatusBadge({ status, compact = false, className }: NspdStatusBadgeProps) {
  const Icon = STATUS_ICONS[status]
  const label = compact ? STATUS_LABELS_TABLE[status] : STATUS_LABELS_DETAIL[status]
  return (
    <Badge
      variant="outline"
      className={cn(
        "gap-1 border font-normal [&>svg]:size-3.5",
        STATUS_TONES[status],
        status === "processing" && "[&>svg]:motion-safe:animate-pulse",
        className
      )}
    >
      <HugeiconsIcon icon={Icon} strokeWidth={2} />
      {label}
    </Badge>
  )
}
