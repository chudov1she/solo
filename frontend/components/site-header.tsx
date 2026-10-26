import type { ReactNode } from "react"

import { Separator } from "@/components/ui/separator"
import { SidebarTrigger } from "@/components/ui/sidebar"

type SiteHeaderProps = {
  title?: string
  actions?: ReactNode
}

export function SiteHeader({ title = "Дашборд", actions }: SiteHeaderProps) {
  return (
    <header className="sticky top-0 z-20 flex h-(--header-height) shrink-0 items-center gap-2 rounded-t-xl border-b bg-background transition-[width,height] ease-linear group-has-data-[collapsible=icon]/sidebar-wrapper:h-(--header-height)">
      <div className="flex w-full items-center gap-1 px-4 lg:gap-2 lg:px-6">
        <SidebarTrigger className="-ms-1" />
        <Separator
          orientation="vertical"
          className="mx-2 mt-1 data-[orientation=vertical]:h-6"
        />
        <h1 className="text-base font-medium">{title}</h1>
        {actions ? <div className="ms-auto flex items-center gap-2">{actions}</div> : null}
      </div>
    </header>
  )
}
