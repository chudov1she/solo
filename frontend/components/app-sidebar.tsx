"use client"

import * as React from "react"
import Link from "next/link"

import { NavMain } from "@/components/nav-main"
import { NavSecondary } from "@/components/nav-secondary"
import { NavUser } from "@/components/nav-user"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
} from "@/components/ui/sidebar"
import { HugeiconsIcon } from "@hugeicons/react"
import {
  DashboardSquare01Icon,
  Settings05Icon,
  Database01Icon,
  DiscoverSquareIcon,
  UserMultipleIcon,
  FileSearchIcon,
  MapsLocation01Icon,
} from "@hugeicons/core-free-icons"

const data = {
  navMain: [
    {
      title: "Дашборд",
      url: "/",
      icon: (
        <HugeiconsIcon icon={DashboardSquare01Icon} strokeWidth={2} />
      ),
    },
    {
      title: "Реестр NSPD",
      url: "/registry-nspd",
      icon: (
        <HugeiconsIcon icon={Database01Icon} strokeWidth={2} />
      ),
    },
    {
      title: "Тендеры",
      url: "/tenders",
      icon: (
        <HugeiconsIcon icon={FileSearchIcon} strokeWidth={2} />
      ),
    },
    {
      title: "Карты",
      url: "/maps",
      icon: (
        <HugeiconsIcon icon={MapsLocation01Icon} strokeWidth={2} />
      ),
    },
    {
      title: "Пользователи",
      url: "/users",
      icon: (
        <HugeiconsIcon icon={UserMultipleIcon} strokeWidth={2} />
      ),
    },
  ],
  navSecondary: [
    {
      title: "Настройки",
      url: "/settings",
      icon: (
        <HugeiconsIcon icon={Settings05Icon} strokeWidth={2} />
      ),
    },
  ],
}

type AppSidebarProps = React.ComponentProps<typeof Sidebar> & {
  user: {
    name: string
    email: string
    avatar: string
  }
}

export function AppSidebar({ user, ...props }: AppSidebarProps) {
  return (
    <Sidebar collapsible="offcanvas" {...props}>
      <SidebarHeader>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton
              asChild
              className="data-[slot=sidebar-menu-button]:p-1.5!"
            >
              <Link href="/">
                <HugeiconsIcon icon={DiscoverSquareIcon} strokeWidth={2} className="size-5!" />
                <span className="text-base font-semibold">Admin Panel</span>
              </Link>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        <NavMain items={data.navMain} />
        <NavSecondary items={data.navSecondary} className="mt-auto" />
      </SidebarContent>
      <SidebarFooter>
        <NavUser user={user} />
      </SidebarFooter>
    </Sidebar>
  )
}
