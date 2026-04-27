import React from "react"

import { AppSidebar } from "@/components/app-sidebar"
import { DashboardStats } from "@/components/dashboard-stats"
import { MobileBottomNav } from "@/components/mobile-bottom-nav"
import { SiteHeader } from "@/components/site-header"
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar"
import { getServerSession } from "next-auth"
import { redirect } from "next/navigation"

import { authOptions } from "@/lib/auth-options"

export default async function Page() {
  const session = await getServerSession(authOptions)

  if (!session?.user) {
    redirect("/login")
  }

  return (
    <SidebarProvider
      style={
        {
          "--sidebar-width": "calc(var(--spacing) * 72)",
          "--header-height": "calc(var(--spacing) * 12)",
        } as React.CSSProperties
      }
    >
      <AppSidebar
        variant="inset"
        user={{
          name: session.user.name ?? "Admin",
          email: session.user.email ?? "admin@example.com",
          avatar: session.user.image ?? "/avatars/admin.jpg",
        }}
      />
      <SidebarInset>
        <SiteHeader title="Дашборд" />
        <div className="flex min-w-0 flex-1 flex-col overflow-x-hidden">
          <div className="@container/main flex min-w-0 flex-1 flex-col gap-2 overflow-x-hidden p-4 pb-24 md:p-6 md:pb-6">
            <DashboardStats />
          </div>
        </div>
        <MobileBottomNav />
      </SidebarInset>
    </SidebarProvider>
  )
}
