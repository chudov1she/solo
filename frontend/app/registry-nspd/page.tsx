import { getServerSession } from "next-auth"
import { redirect } from "next/navigation"

import { AppSidebar } from "@/components/app-sidebar"
import { MobileBottomNav } from "@/components/mobile-bottom-nav"
import { SiteHeader } from "@/components/site-header"
import { NspdRegistryWorkspace } from "@/components/registry-nspd/nspd-registry-workspace"
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar"
import { authOptions } from "@/lib/auth-options"

export default async function RegistryNspdPage() {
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
        <SiteHeader title="Реестр NSPD" />
        <div className="flex flex-1 flex-col">
          <div className="@container/main flex flex-1 flex-col gap-2 p-4 pb-24 md:p-6 md:pb-6">
            <NspdRegistryWorkspace />
          </div>
        </div>
        <MobileBottomNav />
      </SidebarInset>
    </SidebarProvider>
  )
}
