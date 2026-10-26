import React from "react"
import { getServerSession } from "next-auth"
import { redirect } from "next/navigation"

import { AppSidebar } from "@/components/app-sidebar"
import { MapsPageShell } from "@/components/maps/maps-page-shell"
import { MobileBottomNav } from "@/components/mobile-bottom-nav"
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar"
import { authOptions } from "@/lib/auth-options"

export default async function MapsPage() {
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
      <SidebarInset className="min-h-0 overflow-hidden">
        <MapsPageShell />
        <MobileBottomNav />
      </SidebarInset>
    </SidebarProvider>
  )
}
