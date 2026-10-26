"use client"

import * as React from "react"
import { useSearchParams } from "next/navigation"

import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { TendersBasicSettings } from "@/components/settings/tenders-basic-settings"
import { TendersEmailSettings } from "@/components/settings/tenders-email-settings"
import { TendersPlatformsSettings } from "@/components/settings/tenders-platforms-settings"
import { LlmPromptsManager } from "@/components/settings/llm-prompts-manager"
import { RegexFiltersManager } from "@/components/settings/regex-filters-manager"
import { NspdBasicSettings } from "@/components/settings/nspd-basic-settings"
import { MapsSettings } from "@/components/settings/maps-settings"
import { useIsMobile } from "@/hooks/use-mobile"

type TabValue = "tenders" | "nspd" | "maps"
type TendersSubTab = "basic" | "platforms" | "llm" | "regex"

export function SettingsTabs() {
  const isMobile = useIsMobile()
  const searchParams = useSearchParams()
  
  const [mainTab, setMainTab] = React.useState<TabValue>("tenders")
  const [tendersSubTab, setTendersSubTab] = React.useState<TendersSubTab>("basic")

  React.useEffect(() => {
    const tab = searchParams.get("tab") as TabValue | null
    const subTab = searchParams.get("sub") as TendersSubTab | null
    if (tab && ["tenders", "nspd", "maps"].includes(tab)) {
      setMainTab(tab)
    }
    if (subTab && ["basic", "platforms", "llm", "regex"].includes(subTab)) {
      setTendersSubTab(subTab)
    }
  }, [searchParams])

  const handleMainTabChange = (value: string) => {
    setMainTab(value as TabValue)
    const url = new URL(window.location.href)
    url.searchParams.set("tab", value)
    if (value !== "tenders") {
      url.searchParams.delete("sub")
    } else {
      url.searchParams.set("sub", tendersSubTab)
    }
    window.history.replaceState({}, "", url)
  }

  const handleTendersSubTabChange = (value: string) => {
    setTendersSubTab(value as TendersSubTab)
    const url = new URL(window.location.href)
    url.searchParams.set("sub", value)
    window.history.replaceState({}, "", url)
  }

  return (
    <Tabs value={mainTab} onValueChange={handleMainTabChange} className="w-full">
      <TabsList className="mb-6 grid w-full grid-cols-1 gap-2 sm:grid-cols-3">
        <TabsTrigger value="tenders">Тендеры</TabsTrigger>
        <TabsTrigger value="nspd">NSPD</TabsTrigger>
        <TabsTrigger value="maps">Карты</TabsTrigger>
      </TabsList>

      <TabsContent value="tenders" className="space-y-6">
        <Tabs value={tendersSubTab} onValueChange={handleTendersSubTabChange}>
          {isMobile ? (
            <div className="mb-4">
              <Select value={tendersSubTab} onValueChange={handleTendersSubTabChange}>
                <SelectTrigger className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="basic">Основные</SelectItem>
                  <SelectItem value="platforms">Площадки</SelectItem>
                  <SelectItem value="llm">LLM-инструкции</SelectItem>
                  <SelectItem value="regex">Фильтры отбора</SelectItem>
                </SelectContent>
              </Select>
            </div>
          ) : (
            <div className="mb-4">
              <TabsList className="w-full justify-start">
                <TabsTrigger value="basic">Основные</TabsTrigger>
                <TabsTrigger value="platforms">Площадки</TabsTrigger>
                <TabsTrigger value="llm">LLM-инструкции</TabsTrigger>
                <TabsTrigger value="regex">Фильтры отбора</TabsTrigger>
              </TabsList>
            </div>
          )}

          <TabsContent value="basic" className="space-y-6">
            <TendersBasicSettings />
            <TendersEmailSettings />
          </TabsContent>

          <TabsContent value="platforms">
            <TendersPlatformsSettings />
          </TabsContent>

          <TabsContent value="llm">
            <LlmPromptsManager />
          </TabsContent>

          <TabsContent value="regex">
            <RegexFiltersManager />
          </TabsContent>
        </Tabs>
      </TabsContent>

      <TabsContent value="nspd">
        <NspdBasicSettings />
      </TabsContent>

      <TabsContent value="maps">
        <MapsSettings />
      </TabsContent>
    </Tabs>
  )
}
