"use client"

import { create } from "zustand"
import { persist } from "zustand/middleware"

export const NSPD_MAIN_TABS = ["nspd"] as const

export type NspdMainTab = (typeof NSPD_MAIN_TABS)[number]

type SettingsUiState = {
  nspdMainTab: NspdMainTab
  setNspdMainTab: (tab: NspdMainTab) => void
}

export const useSettingsUiStore = create<SettingsUiState>()(
  persist(
    (set) => ({
       nspdMainTab: "nspd",
       setNspdMainTab: (tab) => set({ nspdMainTab: tab }),
     }),
    {
      name: "solo.settings.ui",
      partialize: (state) => ({
        nspdMainTab: state.nspdMainTab,
      }),
    }
  )
)
