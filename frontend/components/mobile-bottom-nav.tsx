"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import {
  DashboardSquare01Icon,
  Database01Icon,
  Settings05Icon,
  FileSearchIcon,
} from "@hugeicons/core-free-icons"
import { HugeiconsIcon } from "@hugeicons/react"

import { cn } from "@/lib/utils"

const items = [
  {
    title: "Дашборд",
    href: "/",
    icon: DashboardSquare01Icon,
  },
  {
    title: "Реестр NSPD",
    href: "/registry-nspd",
    icon: Database01Icon,
  },
  {
    title: "Тендеры",
    href: "/tenders",
    icon: FileSearchIcon,
  },
  {
    title: "Настройки",
    href: "/settings",
    icon: Settings05Icon,
  },
]

export function MobileBottomNav() {
  const pathname = usePathname()

  return (
    <nav className="fixed inset-x-0 bottom-0 z-40 border-t bg-background pb-[calc(env(safe-area-inset-bottom)+0.25rem)] backdrop-blur supports-[backdrop-filter]:bg-background/80 md:hidden">
      <div className="mx-auto grid max-w-lg grid-cols-4 gap-1 p-1">
        {items.map((item) => {
          const isActive =
            item.href === "/tenders"
              ? pathname === "/tenders" || pathname.startsWith("/tenders/")
              : item.href === "/settings"
                ? pathname === "/settings" || pathname.startsWith("/settings/")
                : pathname === item.href
          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "group flex flex-col items-center justify-center rounded-md px-2 py-2 text-xs transition-colors",
                isActive
                  ? "text-foreground"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              <HugeiconsIcon
                icon={item.icon}
                strokeWidth={2}
                className={cn(
                  "mb-1 size-5 transition-colors",
                  isActive ? "text-foreground" : "text-muted-foreground group-hover:text-foreground"
                )}
              />
              <span className={cn(isActive ? "font-medium text-foreground" : "")}>
                {item.title}
              </span>
            </Link>
          )
        })}
      </div>
    </nav>
  )
}