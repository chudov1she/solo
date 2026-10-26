export type RealtyHealth = {
  status: string
  scheduler_running: boolean
  jobs_count: number
  database_initialized: boolean
}

export type RealtyRunDetailItem = {
  region?: string
  city?: string
  fetched_ads?: number
  filtered_ads?: number
  new_listings?: number
}

export type RealtyRun = {
  id: number
  status: string
  started_at: string | null
  finished_at: string | null
  total_ads: number
  total_filtered_ads: number
  total_new_listings: number
  reports_generated: boolean
  emails_sent: boolean
  error_message: string | null
  details: RealtyRunDetailItem[]
}

export type RealtyRunsPage = {
  total: number
  limit: number
  offset: number
  items: RealtyRun[]
}

export type RealtyCategoryConfig = {
  id: number
  name: string
  color: string
  square_min: number | null
  square_max: number | null
  exclude_keywords: string[]
  exclude_building_types: string[]
}

export type RealtySearchSettings = {
  limit: number
  fetch_for_yesterday: boolean
  nedvigimost_type: number | null
  categories: RealtyCategoryConfig[]
  schedule_times: string[]
  active_weekdays: string[]
  recipient_emails: string[]
  email_send_enabled: boolean
  price_min: number | null
  price_max: number | null
  ai_enabled: boolean | null
  ai_min_score: number
  ai_system_prompt: string | null
  ai_user_prompt_template: string | null
  torgi_enabled: boolean | null
  torgi_region_codes: string | null
  torgi_transaction_type: "all" | "sale" | "rent"
  torgi_ai_system_prompt: string | null
  torgi_ai_sale_prompt_template: string | null
  torgi_ai_rent_prompt_template: string | null
}

export type RealtyFilters = {
  price_min: number | null
  price_max: number | null
  ai_enabled: boolean | null
  ai_min_score: number
  ai_system_prompt: string | null
  ai_user_prompt_template: string | null
  torgi_enabled: boolean | null
  torgi_region_codes: string | null
  torgi_transaction_type: "all" | "sale" | "rent"
  torgi_ai_system_prompt: string | null
  torgi_ai_sale_prompt_template: string | null
  torgi_ai_rent_prompt_template: string | null
  schedule_times: string[]
  active_weekdays: string[]
  recipient_emails: string[]
  email_send_enabled: boolean
  categories: RealtyCategoryConfig[]
}

export type RealtyFiltersUpdatePayload = {
  price_min: number | null
  price_max: number | null
  ai_enabled: boolean | null
  ai_min_score: number
  ai_system_prompt: string | null
  ai_user_prompt_template: string | null
  torgi_enabled: boolean | null
  torgi_region_codes: string | null
  torgi_transaction_type: "all" | "sale" | "rent"
  torgi_ai_system_prompt: string | null
  torgi_ai_sale_prompt_template: string | null
  torgi_ai_rent_prompt_template: string | null
  schedule_times?: string[] | null
  active_weekdays?: string[] | null
  recipient_emails?: string[] | null
  email_send_enabled?: boolean | null
}

export type RealtyProperty = {
  id: number
  address: string
  area: number
  city: string
  lat: number | null
  lng: number | null
  current_price: number | null
  current_url: string
  current_title?: string | null
  current_image_url?: string | null
  description?: string | null
  sources: string[]
  category_id: number | null
  category_name: string | null
  category_color: string | null
  transaction_type: string | null
  lot_code: string | null
  first_seen_at: string
  last_seen_at: string
}

export type RealtyPriceHistoryItem = {
  id: number
  price: number | null
  url: string
  source: string
  observed_at: string
  title?: string | null
  image_url?: string | null
}

export type RealtyPropertyDetail = RealtyProperty & {
  price_history: RealtyPriceHistoryItem[]
}

export type RealtyObjectsPage = {
  total: number
  items: RealtyProperty[]
}

export type RealtyObjectsQuery = {
  source?: "ads" | "torgi" | "all"
  today?: boolean
  date_from?: string
  date_to?: string
  with_coords?: boolean
  search?: string
  limit?: number
  offset?: number
}

export type RealtyAiPromptsPayload = {
  ai_system_prompt: string | null
  ai_user_prompt_template: string | null
  torgi_ai_system_prompt: string | null
  torgi_ai_sale_prompt_template: string | null
  torgi_ai_rent_prompt_template: string | null
}
