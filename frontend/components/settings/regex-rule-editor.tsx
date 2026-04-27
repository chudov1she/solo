"use client"

import * as React from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Drawer,
  DrawerContent,
  DrawerDescription,
  DrawerFooter,
  DrawerHeader,
  DrawerTitle,
} from "@/components/ui/drawer"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"
import { Textarea } from "@/components/ui/textarea"
import { useIsMobile } from "@/hooks/use-mobile"
import type {
  RegexCategory,
  RegexRuleCreate,
  RegexRuleKind,
  RegexRulePatch,
  RegexRuleRow,
  RegexTargetField,
} from "@/lib/tenders-types"
import { cn } from "@/lib/utils"

export const REGEX_CATEGORY_LABELS: Record<RegexCategory, string> = {
  valuation: "Оценка",
  market_research: "Исследование рынка",
  business_finance: "Бизнес и финансы",
}

export const REGEX_RULE_KIND_LABELS: Record<RegexRuleKind, string> = {
  negative: "Не подходит",
  positive: "Подходит",
  high_confidence: "Точно подходит",
}

export const REGEX_TARGET_FIELD_LABELS: Record<RegexTargetField, string> = {
  title: "Название",
  company: "Компания",
  combined: "Компания + название",
}

function validatePatternClient(pattern: string): string | null {
  const t = pattern.trim()
  if (!t) return "Укажите шаблон регулярного выражения"
  try {
    new RegExp(t)
    return null
  } catch {
    return "Некорректное регулярное выражение"
  }
}

type RegexRuleEditorProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  mode: "create" | "edit"
  defaultCategory: RegexCategory
  rule: RegexRuleRow | null
  onCreate: (body: RegexRuleCreate) => Promise<RegexRuleRow>
  onUpdate: (id: number, body: RegexRulePatch) => Promise<RegexRuleRow>
  onSaved: (row: RegexRuleRow, mode: "create" | "edit") => void
}

function RegexRuleFormFields({
  name,
  setName,
  category,
  setCategory,
  targetField,
  setTargetField,
  ruleKind,
  setRuleKind,
  pattern,
  setPattern,
  enabled,
  setEnabled,
  sortOrder,
  setSortOrder,
  patternError,
  setPatternError,
  showCategory,
}: {
  name: string
  setName: (v: string) => void
  category: RegexCategory
  setCategory: (v: RegexCategory) => void
  targetField: RegexTargetField
  setTargetField: (v: RegexTargetField) => void
  ruleKind: RegexRuleKind
  setRuleKind: (v: RegexRuleKind) => void
  pattern: string
  setPattern: (v: string) => void
  enabled: boolean
  setEnabled: (v: boolean) => void
  sortOrder: string
  setSortOrder: (v: string) => void
  patternError: string | null
  setPatternError: (v: string | null) => void
  showCategory: boolean
}) {
  return (
    <div className="grid gap-4">
      <div className="grid gap-2">
        <Label htmlFor="regex-rule-name">Название</Label>
        <Input
          id="regex-rule-name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Краткое название правила"
          autoComplete="off"
        />
      </div>

      {showCategory ? (
        <div className="grid gap-2">
          <Label>Категория</Label>
          <Select value={category} onValueChange={(v) => setCategory(v as RegexCategory)}>
            <SelectTrigger className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {(Object.keys(REGEX_CATEGORY_LABELS) as RegexCategory[]).map((k) => (
                <SelectItem key={k} value={k}>
                  {REGEX_CATEGORY_LABELS[k]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      ) : null}

      <div className="grid gap-2">
        <Label>Поле для проверки</Label>
        <Select value={targetField} onValueChange={(v) => setTargetField(v as RegexTargetField)}>
          <SelectTrigger className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {(Object.keys(REGEX_TARGET_FIELD_LABELS) as RegexTargetField[]).map((k) => (
              <SelectItem key={k} value={k}>
                {REGEX_TARGET_FIELD_LABELS[k]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <div className="grid gap-2">
        <Label>Тип правила</Label>
        <Select value={ruleKind} onValueChange={(v) => setRuleKind(v as RegexRuleKind)}>
          <SelectTrigger className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {(Object.keys(REGEX_RULE_KIND_LABELS) as RegexRuleKind[]).map((k) => (
              <SelectItem key={k} value={k}>
                {REGEX_RULE_KIND_LABELS[k]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <div className="grid gap-2">
        <Label htmlFor="regex-rule-pattern">Шаблон (regex)</Label>
        <Textarea
          id="regex-rule-pattern"
          value={pattern}
          onChange={(e) => {
            const v = e.target.value
            setPattern(v)
            setPatternError(validatePatternClient(v))
          }}
          rows={4}
          placeholder="Например: оценк|стоимост"
          className={cn("font-mono text-sm", patternError && "border-destructive")}
        />
        {patternError ? <p className="text-destructive text-xs">{patternError}</p> : null}
      </div>

      <div className="grid gap-2 sm:grid-cols-2 sm:gap-4">
        <div className="flex items-center gap-2 pt-2">
          <Checkbox
            id="regex-rule-enabled"
            checked={enabled}
            onCheckedChange={(c) => setEnabled(Boolean(c))}
          />
          <Label htmlFor="regex-rule-enabled" className="cursor-pointer font-normal leading-none">
            Правило включено
          </Label>
        </div>
        <div className="grid gap-2">
          <Label htmlFor="regex-rule-sort">Порядок сортировки</Label>
          <Input
            id="regex-rule-sort"
            type="number"
            inputMode="numeric"
            value={sortOrder}
            onChange={(e) => setSortOrder(e.target.value)}
            min={0}
          />
        </div>
      </div>
    </div>
  )
}

export function RegexRuleEditor({
  open,
  onOpenChange,
  mode,
  defaultCategory,
  rule,
  onCreate,
  onUpdate,
  onSaved,
}: RegexRuleEditorProps) {
  const isMobile = useIsMobile()

  const [name, setName] = React.useState("")
  const [category, setCategory] = React.useState<RegexCategory>(defaultCategory)
  const [targetField, setTargetField] = React.useState<RegexTargetField>("title")
  const [ruleKind, setRuleKind] = React.useState<RegexRuleKind>("positive")
  const [pattern, setPattern] = React.useState("")
  const [enabled, setEnabled] = React.useState(true)
  const [sortOrder, setSortOrder] = React.useState("0")
  const [patternError, setPatternError] = React.useState<string | null>(null)
  const [saving, setSaving] = React.useState(false)

  React.useEffect(() => {
    if (!open) return
    if (mode === "edit" && rule) {
      setName(rule.name)
      setCategory(rule.category)
      setTargetField(rule.target_field)
      setRuleKind(rule.rule_kind)
      setPattern(rule.pattern)
      setEnabled(rule.enabled)
      setSortOrder(String(rule.sort_order ?? 0))
      setPatternError(validatePatternClient(rule.pattern))
    } else {
      setName("")
      setCategory(defaultCategory)
      setTargetField("title")
      setRuleKind("positive")
      setPattern("")
      setEnabled(true)
      setSortOrder("0")
      setPatternError(null)
    }
  }, [open, mode, rule, defaultCategory])

  const nameTrim = name.trim()
  const nameInvalid = nameTrim.length === 0
  const sortParsed = Number.parseInt(sortOrder, 10)
  const sortInvalid = Number.isNaN(sortParsed) || sortParsed < 0

  const canSubmit =
    !nameInvalid && !patternError && !sortInvalid && pattern.trim().length > 0 && !saving

  const handleSubmit = async () => {
    const pe = validatePatternClient(pattern)
    if (pe) {
      setPatternError(pe)
      return
    }
    if (nameInvalid || sortInvalid) return

    setSaving(true)
    try {
      if (mode === "create") {
        const row = await onCreate({
          name: nameTrim,
          category,
          target_field: targetField,
          rule_kind: ruleKind,
          pattern: pattern.trim(),
          enabled,
          sort_order: sortParsed,
        })
        onSaved(row, "create")
      } else if (rule) {
        const row = await onUpdate(rule.id, {
          name: nameTrim,
          category,
          target_field: targetField,
          rule_kind: ruleKind,
          pattern: pattern.trim(),
          enabled,
          sort_order: sortParsed,
        })
        onSaved(row, "edit")
      }
      onOpenChange(false)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Не удалось сохранить")
    } finally {
      setSaving(false)
    }
  }

  const title = mode === "create" ? "Новое правило" : "Редактирование правила"
  const description =
    mode === "create"
      ? "Заполните все поля. Шаблон проверяется как регулярное выражение Python."
      : `Правило #${rule?.id ?? ""}`

  const form = (
    <RegexRuleFormFields
      name={name}
      setName={setName}
      category={category}
      setCategory={setCategory}
      targetField={targetField}
      setTargetField={setTargetField}
      ruleKind={ruleKind}
      setRuleKind={setRuleKind}
      pattern={pattern}
      setPattern={setPattern}
      enabled={enabled}
      setEnabled={setEnabled}
      sortOrder={sortOrder}
      setSortOrder={setSortOrder}
      patternError={patternError}
      setPatternError={setPatternError}
      showCategory
    />
  )

  const footer = (
    <div className="flex w-full flex-col-reverse gap-2 sm:flex-row sm:justify-end">
      <Button type="button" variant="outline" onClick={() => onOpenChange(false)} disabled={saving}>
        Отмена
      </Button>
      <Button type="button" onClick={() => void handleSubmit()} disabled={!canSubmit}>
        {saving ? "Сохранение…" : mode === "create" ? "Создать" : "Сохранить"}
      </Button>
    </div>
  )

  if (isMobile) {
    return (
      <Drawer open={open} onOpenChange={onOpenChange}>
        <DrawerContent className="flex !max-h-[min(92dvh,100svh)] flex-col gap-0 overflow-hidden !p-0 !pb-[max(10px,env(safe-area-inset-bottom,0px))]">
          <DrawerHeader className="shrink-0 border-b px-4 pb-3 pt-2 text-start sm:px-5">
            <DrawerTitle className="text-base leading-tight sm:text-lg">{title}</DrawerTitle>
            <DrawerDescription className="text-xs sm:text-sm">{description}</DrawerDescription>
          </DrawerHeader>
          <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pb-4 pt-2 [-webkit-overflow-scrolling:touch] sm:px-5">
            {form}
          </div>
          <DrawerFooter className="shrink-0 border-t pt-4">{footer}</DrawerFooter>
        </DrawerContent>
      </Drawer>
    )
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="flex w-full max-w-lg flex-col gap-0 overflow-hidden p-0 sm:max-w-lg">
        <SheetHeader className="border-b px-6 py-4 text-start">
          <SheetTitle>{title}</SheetTitle>
          <SheetDescription>{description}</SheetDescription>
        </SheetHeader>
        <div className="min-h-0 flex-1 overflow-y-auto px-6 py-4">{form}</div>
        <SheetFooter className="border-t">{footer}</SheetFooter>
      </SheetContent>
    </Sheet>
  )
}
