export type ParseExecutionMode = "mock" | "real"

export type ServiceSettings = {
  min_tender_amount: number
  include_tenders_without_amount: boolean
  parse_execution_mode: ParseExecutionMode
  browser_headless: boolean
  browser_timeout_ms: number
  llm_batch_size: number
  settings_version: number
  email_send_enabled: boolean
  /** Email получателей через запятую */
  email_recipients: string
  email_subject: string
  /** Отправлять письмо даже если нет новых тендеров */
  email_send_empty: boolean
  keys_overridden_from_database: string[]
}

export type ServiceSettingsPatch = Partial<{
  min_tender_amount: number
  include_tenders_without_amount: boolean
  parse_execution_mode: ParseExecutionMode
  browser_headless: boolean
  browser_timeout_ms: number
  llm_batch_size: number
  settings_version: number
  email_send_enabled: boolean
  email_recipients: string
  email_subject: string
  email_send_empty: boolean
}>

export type PlatformRow = {
  id: number
  code: string
  display_name: string
  enabled: boolean
  days_back: number
  sort_order: number
  config_json: string | null
  created_at?: string | null
  updated_at?: string | null
}

export type PlatformFreshnessRow = {
  code: string
  display_name: string
  enabled: boolean
  status: "healthy" | "warning" | "error" | "unknown" | string
  severity: "info" | "warning" | "critical" | string
  message: string
  last_success_at: string | null
  age_hours: number | null
}

export type TenderTaskRow = {
  id: number
  name: string
  platform_codes: string[]
  days_overrides: Record<string, number>
  created_at?: string | null
  updated_at?: string | null
}

export type ParseRunRow = {
  id: number
  status: string
  trigger_type: string
  task_id?: number | null
  started_at: string | null
  finished_at: string | null
  error_text: string | null
  total_found: number
  total_filtered: number
  settings_version: number
  joined_run_count: number
  created_at?: string | null
  updated_at?: string | null
}

export type ParseStatePayload = {
  type: "parse_state"
  active_run_id: number | null
  parsing: boolean
  run: null | {
    id: number
    status: string
    trigger_type: string
    total_found: number
    total_filtered: number
    started_at: string | null
    finished_at: string | null
    error_text: string | null
  }
}

export type RunTriggerResponse = {
  joined: boolean
  run_id: number
  status?: string | null
  result?: Record<string, unknown> | null
}

export type LlmCategory = "valuation" | "market_research" | "business_finance"

export type LlmProfileRow = {
  id: number
  name: string
  category: LlmCategory
  system_prompt: string
  enabled: boolean
  model_override: string | null
  created_at?: string | null
  updated_at?: string | null
}

export type LlmProfileCreate = {
  name: string
  category: LlmCategory
  system_prompt: string
  enabled: boolean
  model_override?: string | null
}

export type LlmProfilePatch = Partial<{
  name: string
  system_prompt: string
  enabled: boolean
  model_override: string | null
}>

export type LlmTestResponse = {
  profile_id: number
  names: string[]
  results: Array<{
    result: boolean
    confidence?: number
    reason?: string | null
  }>
}

export type RegexCategory = "valuation" | "market_research" | "business_finance"
export type RegexRuleKind = "negative" | "positive" | "high_confidence"
export type RegexTargetField = "title" | "company" | "combined"

export type RegexRuleRow = {
  id: number
  name: string
  target_field: RegexTargetField
  pattern: string
  category: RegexCategory
  rule_kind: RegexRuleKind
  enabled: boolean
  sort_order: number
  created_at?: string | null
  updated_at?: string | null
}

export type RegexRuleCreate = {
  name: string
  target_field: RegexTargetField
  pattern: string
  category: RegexCategory
  rule_kind: RegexRuleKind
  enabled: boolean
  sort_order?: number
}

export type RegexRulePatch = Partial<{
  name: string
  target_field: RegexTargetField
  pattern: string
  enabled: boolean
  sort_order: number
  rule_kind: RegexRuleKind
  category: RegexCategory
}>

export type RegexTestResponse = {
  text: string
  status?: string | null
  confidence?: number | string | null
  matched_rules?: Array<{
    id?: number
    name?: string
    rule_kind?: RegexRuleKind
    category?: RegexCategory
    pattern?: string
    target_field?: RegexTargetField
  }>
  categories?: Record<
    string,
    {
      status: string
      confidence?: number | string | null
      matched_rules: Array<{
        id?: number
        name?: string
        rule_kind?: RegexRuleKind
        category?: RegexCategory
        pattern?: string
        target_field?: RegexTargetField
      }>
    }
  >
}

export type SchedulerTriggerType = "cron" | "interval"

export type SchedulerJobRow = {
  id: number
  name: string
  trigger_type: SchedulerTriggerType
  cron_expr: string | null
  interval_seconds: number | null
  timezone: string
  enabled: boolean
  config: Record<string, any>
  last_run_at: string | null
  next_run_at: string | null
  created_at: string | null
  updated_at: string | null
}

export type SchedulerJobCreate = {
  name: string
  trigger_type?: SchedulerTriggerType
  cron_expr?: string | null
  interval_seconds?: number | null
  timezone?: string
  enabled?: boolean
  config?: Record<string, any>
}

export type SchedulerJobPatch = {
  name?: string
  trigger_type?: SchedulerTriggerType
  cron_expr?: string | null
  interval_seconds?: number | null
  timezone?: string
  enabled?: boolean
  config?: Record<string, any>
}

export type RunPlatformStat = {
  platform_code: string
  total_found: number
  total_filtered: number
  started_at: string | null
  finished_at: string | null
}

export type RunItemRegexCategory = {
  category_key: string
  status: string
  confidence: number | null
}

export type RunItem = {
  id: number
  external_id: string
  title: string
  company: string | null
  platform_code: string
  href: string | null
  price_display: string | null
  sum: number | null
  date_to_display: string | null
  /** Итоговая категория отбора (RU), см. пайплайн */
  category?: string | null
  /** Прошёл полный пайплайн отбора */
  passed_filter?: boolean
  is_selected?: boolean
  /** Ветка, по которой тендер отобран (valuation / market_research / business_finance) */
  selection_category_key?: string | null
  price_pass: boolean | null
  /** Код из пайплайна при неудаче цены: no_amount, below_min_amount, bad_sum */
  price_reason_code?: string | null
  /** Человекочитаемое пояснение к ценовому фильтру */
  price_reason_detail?: string | null
  regex_status: string | null
  regex_confidence: number | null
  /** Три regex-ветки (если тендер дошёл до классификации) */
  regex_categories?: RunItemRegexCategory[]
  llm_decision: boolean | null
  llm_confidence: number | null
  llm_reason: string | null
  primary_reason?: string | null
  created_at: string | null
}

export type RunLogEntry = {
  id: number
  level: string
  message: string
  stage: string | null
  platform_code: string | null
  created_at: string | null
}
