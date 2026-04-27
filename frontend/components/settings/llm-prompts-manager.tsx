"use client"

import * as React from "react"
import { toast } from "sonner"

import { listLlmProfiles, patchLlmProfile, testLlmProfile } from "@/lib/tenders-admin-api"
import type { LlmProfileRow, LlmCategory } from "@/lib/tenders-types"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { Skeleton } from "@/components/ui/skeleton"
import { Drawer, DrawerClose, DrawerContent, DrawerDescription, DrawerFooter, DrawerHeader, DrawerTitle, DrawerTrigger } from "@/components/ui/drawer"
import { HugeiconsIcon } from "@hugeicons/react"
import { FloppyDiskIcon, Edit01Icon, TestTubeIcon } from "@hugeicons/core-free-icons"
import { useIsMobile } from "@/hooks/use-mobile"

const CATEGORY_NAMES: Record<LlmCategory, string> = {
  valuation: "Оценка",
  market_research: "Исследование рынка",
  business_finance: "Бизнес и финансы",
}

const CATEGORY_DESCRIPTIONS: Record<LlmCategory, string> = {
  valuation: "Настройка для автоматического поиска тендеров на оценку имущества и активов",
  market_research: "Настройка для автоматического поиска тендеров на маркетинговые исследования",
  business_finance: "Настройка для автоматического поиска тендеров на консалтинг и финансовые услуги",
}

export function LlmPromptsManager() {
  const isMobile = useIsMobile()
  const [profiles, setProfiles] = React.useState<LlmProfileRow[]>([])
  const [loading, setLoading] = React.useState(true)

  const load = React.useCallback(async () => {
    setLoading(true)
    try {
      setProfiles(await listLlmProfiles())
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Не удалось загрузить промпты")
    } finally {
      setLoading(false)
    }
  }, [])

  React.useEffect(() => {
    void load()
  }, [load])

  const profilesByCategory = React.useMemo(() => {
    const grouped: Record<LlmCategory, LlmProfileRow[]> = {
      valuation: [],
      market_research: [],
      business_finance: [],
    }
    for (const p of profiles) {
      if (p.category in grouped) {
        grouped[p.category].push(p)
      }
    }
    return grouped
  }, [profiles])

  const handleUpdate = async (profileId: number, updates: Partial<LlmProfileRow>) => {
    try {
      const updated = await patchLlmProfile(profileId, updates)
      setProfiles((prev) => prev.map((p) => (p.id === profileId ? updated : p)))
      toast.success("Промпт обновлен")
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка обновления")
    }
  }

  if (loading) {
    return <Skeleton className="h-96 w-full" />
  }

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      {(Object.keys(CATEGORY_NAMES) as LlmCategory[]).map((category) => (
        <CategoryCard
          key={category}
          isMobile={isMobile}
          category={category}
          profiles={profilesByCategory[category]}
          onUpdate={handleUpdate}
        />
      ))}
    </div>
  )
}

function CategoryCard({
  isMobile,
  category,
  profiles,
  onUpdate,
}: {
  isMobile: boolean
  category: LlmCategory
  profiles: LlmProfileRow[]
  onUpdate: (profileId: number, updates: Partial<LlmProfileRow>) => Promise<void>
}) {
  const mainProfile = profiles[0]

  if (!mainProfile) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>{CATEGORY_NAMES[category]}</CardTitle>
          <CardDescription>{CATEGORY_DESCRIPTIONS[category]}</CardDescription>
        </CardHeader>
        <CardContent>
          <p className="text-muted-foreground text-sm">Промпт не найден</p>
        </CardContent>
      </Card>
    )
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{CATEGORY_NAMES[category]}</CardTitle>
        <CardDescription>{CATEGORY_DESCRIPTIONS[category]}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex items-center gap-3">
          <Checkbox
            id={`enabled-${category}`}
            checked={mainProfile.enabled}
            onCheckedChange={(checked) => void onUpdate(mainProfile.id, { enabled: Boolean(checked) })}
          />
          <Label htmlFor={`enabled-${category}`} className="cursor-pointer">
            Включить автоматический отбор
          </Label>
        </div>

        <Drawer direction="right">
          <DrawerTrigger asChild>
            <Button variant="default" className="w-full">
              <HugeiconsIcon icon={Edit01Icon} className="h-4 w-4" />
              Редактировать инструкцию
            </Button>
          </DrawerTrigger>
          <DrawerContent
            className="fixed right-0 top-0 h-full"
            style={isMobile ? { width: "100vw", maxWidth: "100vw" } : { width: "40vw", maxWidth: "40vw" }}
          >
            <PromptEditor profile={mainProfile} onSave={(updates) => onUpdate(mainProfile.id, updates)} />
          </DrawerContent>
        </Drawer>

        <Drawer direction="right">
          <DrawerTrigger asChild>
            <Button variant="outline" className="w-full gap-2">
              <HugeiconsIcon icon={TestTubeIcon} className="h-4 w-4" />
              Проверить
            </Button>
          </DrawerTrigger>
          <DrawerContent
            className="fixed right-0 top-0 h-full"
            style={isMobile ? { width: "100vw", maxWidth: "100vw" } : { width: "40vw", maxWidth: "40vw" }}
          >
            <PromptTester profile={mainProfile} />
          </DrawerContent>
        </Drawer>
      </CardContent>
    </Card>
  )
}

function PromptEditor({
  profile,
  onSave,
}: {
  profile: LlmProfileRow
  onSave: (updates: Partial<LlmProfileRow>) => Promise<void>
}) {
  const [prompt, setPrompt] = React.useState(profile.system_prompt)
  const [saving, setSaving] = React.useState(false)

  const handleSave = async () => {
    setSaving(true)
    try {
      await onSave({ system_prompt: prompt })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="flex flex-col h-full">
      <DrawerHeader className="flex-shrink-0">
        <DrawerTitle>Редактировать инструкцию: {CATEGORY_NAMES[profile.category]}</DrawerTitle>
        <DrawerDescription>
          Опишите, как определять подходящие тендеры для этой категории
        </DrawerDescription>
      </DrawerHeader>
      <div className="flex-1 overflow-y-auto px-6 py-4">
        <div className="grid gap-2">
          <Label htmlFor="prompt-text">Текст инструкции</Label>
          <Textarea
            id="prompt-text"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            rows={25}
            className="font-mono text-sm"
          />
        </div>
      </div>
      <DrawerFooter className="flex-shrink-0">
        <Button className="w-full gap-2" onClick={() => void handleSave()} disabled={saving}>
          <HugeiconsIcon icon={FloppyDiskIcon} className="h-4 w-4" />
          {saving ? "Сохранение..." : "Сохранить"}
        </Button>
      </DrawerFooter>
    </div>
  )
}

function PromptTester({ profile }: { profile: LlmProfileRow }) {
  const [testInput, setTestInput] = React.useState("")
  const [testing, setTesting] = React.useState(false)
  const [results, setResults] = React.useState<Array<{ name: string; decision: boolean; reason?: string | null }>>([])

  const handleTest = async () => {
    const names = testInput
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean)

    if (names.length === 0) {
      toast.error("Введите хотя бы одно название тендера")
      return
    }

    setTesting(true)
    try {
      const response = await testLlmProfile(profile.id, names)
      // Backend возвращает names и results отдельно, нужно объединить
      const combinedResults = response.results.map((r, idx) => ({
        name: response.names[idx] || "",
        decision: r.result,
        reason: r.reason,
      }))
      setResults(combinedResults)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка тестирования")
    } finally {
      setTesting(false)
    }
  }

  return (
    <div className="flex flex-col h-full">
      <DrawerHeader className="flex-shrink-0">
        <DrawerTitle>Проверить: {CATEGORY_NAMES[profile.category]}</DrawerTitle>
        <DrawerDescription>
          Введите названия тендеров (по одному на строку) для проверки работы отбора
        </DrawerDescription>
      </DrawerHeader>
      <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
        <div className="grid gap-2">
          <Label htmlFor="test-input">Названия тендеров</Label>
          <Textarea
            id="test-input"
            value={testInput}
            onChange={(e) => setTestInput(e.target.value)}
            rows={8}
            placeholder="Оценка недвижимости&#10;Маркетинговое исследование&#10;Консалтинг"
          />
        </div>

        {results.length > 0 && (
          <div className="space-y-2 rounded-lg border p-4">
            <p className="text-sm font-medium">Результаты:</p>
            {results.map((r, idx) => (
              <div key={idx} className="flex items-start gap-2 rounded border p-2 text-sm">
                <span className={r.decision ? "text-green-600" : "text-muted-foreground"}>
                  {r.decision ? "✓" : "✗"}
                </span>
                <div className="flex-1">
                  <p className="font-medium">{r.name}</p>
                  {r.reason && <p className="text-muted-foreground text-xs">{r.reason}</p>}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
      <DrawerFooter className="flex-shrink-0">
        <Button className="w-full" onClick={() => void handleTest()} disabled={testing}>
          {testing ? "Проверка..." : "Проверить"}
        </Button>
      </DrawerFooter>
    </div>
  )
}
