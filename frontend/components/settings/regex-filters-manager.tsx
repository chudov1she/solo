"use client"

import * as React from "react"
import { toast } from "sonner"

import {
  RegexRuleEditor,
  REGEX_CATEGORY_LABELS,
  REGEX_RULE_KIND_LABELS,
  REGEX_TARGET_FIELD_LABELS,
} from "@/components/settings/regex-rule-editor"
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Textarea } from "@/components/ui/textarea"
import { Checkbox } from "@/components/ui/checkbox"
import {
  createRegexRule,
  deleteRegexRule,
  listRegexRules,
  patchRegexRule,
  testRegexRules,
} from "@/lib/tenders-admin-api"
import type { RegexCategory, RegexRuleRow, RegexTestResponse } from "@/lib/tenders-types"
import { HugeiconsIcon } from "@hugeicons/react"
import { Add01Icon, Delete02Icon, Edit02Icon, TestTubeIcon } from "@hugeicons/core-free-icons"

export function RegexFiltersManager() {
  const [rules, setRules] = React.useState<RegexRuleRow[]>([])
  const [loading, setLoading] = React.useState(true)
  const [testDialogOpen, setTestDialogOpen] = React.useState(false)

  const [editorOpen, setEditorOpen] = React.useState(false)
  const [editorRule, setEditorRule] = React.useState<RegexRuleRow | null>(null)
  const [editorDefaultCategory, setEditorDefaultCategory] = React.useState<RegexCategory>("valuation")
  const [deleteConfirmId, setDeleteConfirmId] = React.useState<number | null>(null)
  const [deleteInProgress, setDeleteInProgress] = React.useState(false)

  const load = React.useCallback(async () => {
    setLoading(true)
    try {
      setRules(await listRegexRules())
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Не удалось загрузить фильтры")
    } finally {
      setLoading(false)
    }
  }, [])

  React.useEffect(() => {
    void load()
  }, [load])

  const rulesByCategory = React.useMemo(() => {
    const grouped: Record<RegexCategory, RegexRuleRow[]> = {
      valuation: [],
      market_research: [],
      business_finance: [],
    }
    for (const r of rules) {
      if (r.category in grouped) {
        grouped[r.category].push(r)
      }
    }
    return grouped
  }, [rules])

  const handleToggleEnabled = async (ruleId: number, enabled: boolean) => {
    try {
      const updated = await patchRegexRule(ruleId, { enabled })
      setRules((prev) => prev.map((r) => (r.id === ruleId ? updated : r)))
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка обновления")
    }
  }

  const pendingDeleteRule = React.useMemo(
    () => (deleteConfirmId != null ? rules.find((r) => r.id === deleteConfirmId) : undefined),
    [rules, deleteConfirmId],
  )

  const confirmDelete = async () => {
    if (deleteConfirmId == null || deleteInProgress) return
    const ruleId = deleteConfirmId
    setDeleteInProgress(true)
    try {
      await deleteRegexRule(ruleId)
      setRules((prev) => prev.filter((r) => r.id !== ruleId))
      toast.success("Фильтр удалён")
      setDeleteConfirmId(null)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка удаления")
    } finally {
      setDeleteInProgress(false)
    }
  }

  const openCreate = (category: RegexCategory) => {
    setEditorRule(null)
    setEditorDefaultCategory(category)
    setEditorOpen(true)
  }

  const openEdit = (rule: RegexRuleRow) => {
    setEditorRule(rule)
    setEditorDefaultCategory(rule.category)
    setEditorOpen(true)
  }

  const handleSaved = (row: RegexRuleRow, mode: "create" | "edit") => {
    setRules((prev) => {
      const idx = prev.findIndex((r) => r.id === row.id)
      if (idx === -1) return [...prev, row]
      const next = [...prev]
      next[idx] = row
      return next
    })
    toast.success(mode === "create" ? "Правило создано" : "Правило сохранено")
  }

  if (loading) {
    return <Skeleton className="h-96 w-full" />
  }

  return (
    <div className="space-y-6">
      <RegexRuleEditor
        open={editorOpen}
        onOpenChange={setEditorOpen}
        mode={editorRule ? "edit" : "create"}
        defaultCategory={editorDefaultCategory}
        rule={editorRule}
        onCreate={createRegexRule}
        onUpdate={patchRegexRule}
        onSaved={handleSaved}
      />

      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle>Быстрая проверка</CardTitle>
            <CardDescription>Проверьте название или описание тендера по всем правилам отбора</CardDescription>
          </div>
          <Button onClick={() => setTestDialogOpen(true)} className="w-full gap-2 sm:w-auto">
            <HugeiconsIcon icon={TestTubeIcon} className="h-4 w-4" />
            Проверить
          </Button>
        </CardHeader>
      </Card>

      <Dialog open={testDialogOpen} onOpenChange={setTestDialogOpen}>
        <DialogContent className="max-w-[95vw] sm:max-w-2xl">
          <RegexTester />
        </DialogContent>
      </Dialog>

      {(Object.keys(REGEX_CATEGORY_LABELS) as RegexCategory[]).map((category) => (
        <CategoryRulesCard
          key={category}
          category={category}
          rules={rulesByCategory[category]}
          onToggleEnabled={handleToggleEnabled}
          onRequestDelete={setDeleteConfirmId}
          onCreate={() => openCreate(category)}
          onEdit={openEdit}
        />
      ))}

      <AlertDialog open={deleteConfirmId != null} onOpenChange={(open) => !open && setDeleteConfirmId(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Удалить правило?</AlertDialogTitle>
            <AlertDialogDescription>
              {pendingDeleteRule
                ? `Правило «${pendingDeleteRule.name}» (#${pendingDeleteRule.id}) будет удалено без восстановления.`
                : "Это действие необратимо."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={deleteInProgress}>Отмена</AlertDialogCancel>
            <Button
              type="button"
              variant="destructive"
              disabled={deleteInProgress}
              onClick={() => void confirmDelete()}
            >
              {deleteInProgress ? "Удаление…" : "Удалить"}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

function CategoryRulesCard({
  category,
  rules,
  onToggleEnabled,
  onRequestDelete,
  onCreate,
  onEdit,
}: {
  category: RegexCategory
  rules: RegexRuleRow[]
  onToggleEnabled: (ruleId: number, enabled: boolean) => Promise<void>
  onRequestDelete: (ruleId: number) => void
  onCreate: () => void
  onEdit: (rule: RegexRuleRow) => void
}) {
  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle>{REGEX_CATEGORY_LABELS[category]}</CardTitle>
          <CardDescription>
            Правила отбора для категории «{REGEX_CATEGORY_LABELS[category].toLowerCase()}»
          </CardDescription>
        </div>
        <Button variant="outline" size="sm" onClick={onCreate} className="w-full gap-2 sm:w-auto">
          <HugeiconsIcon icon={Add01Icon} className="h-4 w-4" />
          Создать
        </Button>
      </CardHeader>
      <CardContent>
        {rules.length === 0 ? (
          <p className="text-muted-foreground text-sm">Нет фильтров</p>
        ) : (
          <div className="overflow-x-auto">
            <div className="min-w-[720px]">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-12">Вкл</TableHead>
                    <TableHead>Название</TableHead>
                    <TableHead>Тип</TableHead>
                    <TableHead>Поле</TableHead>
                    <TableHead>Шаблон</TableHead>
                    <TableHead className="w-28 text-end">Действия</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rules.map((rule) => (
                    <RuleRow
                      key={rule.id}
                      rule={rule}
                      onToggleEnabled={onToggleEnabled}
                      onRequestDelete={onRequestDelete}
                      onEdit={onEdit}
                    />
                  ))}
                </TableBody>
              </Table>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function RuleRow({
  rule,
  onToggleEnabled,
  onRequestDelete,
  onEdit,
}: {
  rule: RegexRuleRow
  onToggleEnabled: (ruleId: number, enabled: boolean) => Promise<void>
  onRequestDelete: (ruleId: number) => void
  onEdit: (rule: RegexRuleRow) => void
}) {
  return (
    <TableRow>
      <TableCell>
        <Checkbox
          checked={rule.enabled}
          onCheckedChange={(checked) => void onToggleEnabled(rule.id, Boolean(checked))}
        />
      </TableCell>
      <TableCell className="max-w-[180px] font-medium">
        <span className="line-clamp-2">{rule.name}</span>
      </TableCell>
      <TableCell>
        <Badge variant="outline" className="font-normal whitespace-nowrap">
          {REGEX_RULE_KIND_LABELS[rule.rule_kind]}
        </Badge>
      </TableCell>
      <TableCell className="text-muted-foreground text-xs whitespace-nowrap">
        {REGEX_TARGET_FIELD_LABELS[rule.target_field]}
      </TableCell>
      <TableCell className="max-w-[280px]">
        <code className="line-clamp-3 break-all text-xs">{rule.pattern}</code>
      </TableCell>
      <TableCell className="text-end">
        <div className="flex justify-end gap-0.5">
          <Button type="button" size="icon-sm" variant="ghost" onClick={() => onEdit(rule)} title="Изменить">
            <HugeiconsIcon icon={Edit02Icon} className="size-4" />
            <span className="sr-only">Изменить</span>
          </Button>
          <Button
            type="button"
            size="icon-sm"
            variant="ghost"
            className="text-destructive hover:text-destructive"
            onClick={() => onRequestDelete(rule.id)}
            title="Удалить"
          >
            <HugeiconsIcon icon={Delete02Icon} className="size-4" />
            <span className="sr-only">Удалить</span>
          </Button>
        </div>
      </TableCell>
    </TableRow>
  )
}

function RegexTester() {
  const [testText, setTestText] = React.useState("")
  const [testing, setTesting] = React.useState(false)
  const [result, setResult] = React.useState<RegexTestResponse | null>(null)

  const formatMatchedRules = React.useCallback(
    (
      matched: Array<{
        id?: number
        name?: string
        rule_kind?: "negative" | "positive" | "high_confidence"
        pattern?: string
      }> = [],
    ): string => {
      if (matched.length === 0) return ""
      return matched
        .map((rule) => {
          const idPart = rule.id != null ? `#${rule.id}` : "#?"
          const namePart = rule.name?.trim() ? ` ${rule.name}` : ""
          const kindLabel = rule.rule_kind ? ` (${REGEX_RULE_KIND_LABELS[rule.rule_kind]})` : ""
          const patternPart = rule.pattern?.trim() ? ` /${rule.pattern}/` : ""
          return `${idPart}${namePart}${kindLabel}${patternPart}`
        })
        .join("; ")
    },
    [],
  )

  const handleTest = async () => {
    if (!testText.trim()) {
      toast.error("Введите текст для проверки")
      return
    }

    setTesting(true)
    try {
      const response = await testRegexRules(testText)
      setResult(response)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Ошибка тестирования")
    } finally {
      setTesting(false)
    }
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle>Проверка текста</DialogTitle>
        <DialogDescription>Введите название или описание тендера для проверки по правилам</DialogDescription>
      </DialogHeader>
      <div className="space-y-4">
        <div className="grid gap-2">
          <Label htmlFor="test-text">Текст тендера</Label>
          <Textarea
            id="test-text"
            value={testText}
            onChange={(e) => setTestText(e.target.value)}
            rows={4}
            placeholder="Введите название или описание тендера..."
          />
        </div>
        <Button className="w-full" onClick={() => void handleTest()} disabled={testing}>
          {testing ? "Проверка..." : "Проверить"}
        </Button>

        {result && result.categories && (
          <div className="space-y-2 rounded-lg border p-4">
            <p className="text-sm font-medium">Результаты по категориям:</p>
            {Object.entries(result.categories).map(([cat, data]) => (
              <div key={cat} className="rounded border p-2">
                <div className="flex items-center justify-between">
                  <span className="font-medium">{REGEX_CATEGORY_LABELS[cat as RegexCategory] || cat}</span>
                  <Badge variant={data.status === "yes" ? "default" : "outline"}>{data.status}</Badge>
                </div>
                {data.confidence && (
                  <p className="text-muted-foreground text-xs">Уверенность: {data.confidence}</p>
                )}
                {data.matched_rules.length > 0 && (
                  <p className="text-muted-foreground text-xs">
                    Совпало правил: {formatMatchedRules(data.matched_rules)}
                  </p>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </>
  )
}
