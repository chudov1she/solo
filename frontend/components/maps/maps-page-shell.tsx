"use client"

import * as React from "react"
import Link from "next/link"
import { Download01Icon, Settings05Icon } from "@hugeicons/core-free-icons"
import { HugeiconsIcon } from "@hugeicons/react"

import { MapsWorkspace } from "@/components/maps/maps-workspace"
import { SiteHeader } from "@/components/site-header"
import { Button } from "@/components/ui/button"

export function MapsPageShell() {
  const [exportOpen, setExportOpen] = React.useState(false)

  return (
    <>
      <SiteHeader
        title="Карты"
        actions={
          <>
            <Button type="button" variant="outline" size="icon-sm" asChild>
              <Link href="/settings?tab=maps" aria-label="Настройки карт">
                <HugeiconsIcon icon={Settings05Icon} strokeWidth={2} className="size-4" />
              </Link>
            </Button>
            <Button type="button" size="sm" onClick={() => setExportOpen(true)} className="gap-1.5">
              <HugeiconsIcon icon={Download01Icon} strokeWidth={2} className="size-4" />
              Выгрузка
            </Button>
          </>
        }
      />
      <div className="relative flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
        <div className="relative min-h-0 flex-1">
          <MapsWorkspace exportOpen={exportOpen} onExportOpenChange={setExportOpen} />
        </div>
      </div>
    </>
  )
}
