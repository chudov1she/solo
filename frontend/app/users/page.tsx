import { getServerSession } from "next-auth"
import { redirect } from "next/navigation"

import { AppSidebar } from "@/components/app-sidebar"
import { MobileBottomNav } from "@/components/mobile-bottom-nav"
import { SiteHeader } from "@/components/site-header"
import { UsersManagement } from "@/components/users/users-management"
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar"
import { authOptions } from "@/lib/auth-options"
import { prisma } from "@/lib/prisma"

export default async function UsersPage() {
  const session = await getServerSession(authOptions)

  if (!session?.user) {
    redirect("/login")
  }

  const users = await prisma.user.findMany({
    orderBy: { createdAt: "desc" },
    select: {
      id: true,
      name: true,
      email: true,
      isSeedAdmin: true,
      lastLoginAt: true,
      createdAt: true,
      updatedAt: true,
    },
  })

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
        <SiteHeader title="Пользователи" />
        <div className="flex flex-1 flex-col">
          <div className="@container/main flex flex-1 flex-col gap-2 py-4 pb-24 md:py-6 md:pb-6">
            <UsersManagement
              initialUsers={users.map((user) => ({
                ...user,
                lastLoginAt: user.lastLoginAt?.toISOString() ?? null,
                createdAt: user.createdAt.toISOString(),
                updatedAt: user.updatedAt.toISOString(),
              }))}
              currentUserId={session.user.id}
            />
          </div>
        </div>
        <MobileBottomNav />
      </SidebarInset>
    </SidebarProvider>
  )
}
