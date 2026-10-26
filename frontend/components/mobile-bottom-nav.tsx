"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { AnimatePresence, LayoutGroup, motion } from "motion/react"
import {
  DashboardSquare01Icon,
  Database01Icon,
  FileSearchIcon,
  MapsLocation01Icon,
  Settings05Icon,
} from "@hugeicons/core-free-icons"
import { HugeiconsIcon } from "@hugeicons/react"

import { cn } from "@/lib/utils"

const items = [
  { href: "/", label: "Дашборд", icon: DashboardSquare01Icon },
  { href: "/registry-nspd", label: "NSPD", icon: Database01Icon },
  { href: "/tenders", label: "Тендеры", icon: FileSearchIcon },
  { href: "/maps", label: "Карты", icon: MapsLocation01Icon },
  { href: "/settings", label: "Ещё", icon: Settings05Icon },
] as const

const spring = {
  type: "spring" as const,
  stiffness: 420,
  damping: 38,
  mass: 0.7,
}

function isActivePath(pathname: string, href: string) {
  if (href === "/") return pathname === "/"
  return pathname === href || pathname.startsWith(`${href}/`)
}

export function MobileBottomNav() {
  const pathname = usePathname()

  return (
    <nav
      aria-label="Основная навигация"
      className="pointer-events-none fixed inset-x-0 bottom-0 z-40 flex justify-center px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] md:hidden"
    >
      <LayoutGroup id="mobile-nav">
        <ul
          className={cn(
            "pointer-events-auto flex max-w-[calc(100vw-1.5rem)] items-center gap-0.5 rounded-full p-1.5",
            "bg-popover/95 text-popover-foreground backdrop-blur supports-[backdrop-filter]:bg-popover/85",
            "shadow-[0_12px_40px_-8px_rgba(0,0,0,0.65),0_4px_14px_-4px_rgba(0,0,0,0.45)]",
            "ring-1 ring-border"
          )}
        >
          {items.map(({ href, label, icon }) => {
            const active = isActivePath(pathname, href)

            return (
              <motion.li key={href} layout transition={spring} className="relative min-w-0">
                <Link
                  href={href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "relative z-10 flex h-11 items-center justify-center rounded-full",
                    active
                      ? "gap-1.5 px-3 text-foreground sm:gap-2 sm:px-4"
                      : "w-11 text-muted-foreground hover:text-foreground"
                  )}
                >
                  {active ? (
                    <motion.span
                      layoutId="nav-active-pill"
                      className="absolute inset-0 -z-10 rounded-full bg-muted"
                      transition={spring}
                    />
                  ) : null}

                  <motion.span
                    layout
                    className="flex size-5 shrink-0 items-center justify-center"
                  >
                    <HugeiconsIcon icon={icon} strokeWidth={active ? 2.25 : 2} className="size-5" />
                  </motion.span>

                  <AnimatePresence initial={false}>
                    {active ? (
                      <motion.span
                        key="label"
                        initial={{ opacity: 0, x: 4 }}
                        animate={{ opacity: 1, x: 0 }}
                        exit={{ opacity: 0, x: 4 }}
                        transition={{ duration: 0.16, ease: [0.22, 1, 0.36, 1] }}
                        className="whitespace-nowrap text-sm font-medium tracking-tight"
                      >
                        {label}
                      </motion.span>
                    ) : null}
                  </AnimatePresence>
                </Link>
              </motion.li>
            )
          })}
        </ul>
      </LayoutGroup>
    </nav>
  )
}
