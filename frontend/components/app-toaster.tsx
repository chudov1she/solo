"use client"

import { Toaster } from "@/components/ui/sonner"
import { useIsMobile } from "@/hooks/use-mobile"

export function AppToaster() {
  const isMobile = useIsMobile()

  return <Toaster position={isMobile ? "top-center" : "top-right"} richColors />
}
