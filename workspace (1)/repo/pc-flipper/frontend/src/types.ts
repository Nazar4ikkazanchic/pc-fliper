export interface Listing {
  id: number; olx_id: string; url: string; title: string; description: string;
  price: number; photo: string; city: string; posted_at: string | null;
  seller_name: string; seller_since: string; seller_listings: number; seller_rating: number;
  has_delivery: boolean; category: string; normalized_model: string; is_bundle: boolean;
  bundle_items: string[]; bundle_separate_value: number; condition_analysis: string;
  red_flags: string[]; green_flags: string[]; score: number;
  score_breakdown: { price?: number; condition?: number; seller?: number; liquidity?: number };
  ai_summary: string; analysis_mode?: string; target_bargain_price: number; market_median: number;
  market_top_avg: number; store_price: number; discount_pct: number;
  source: string; blacklisted: boolean;
}

export interface PcListing {
  id: number; olx_id: string; url: string; title: string; price: number; city: string;
  gpu: string; cpu: string; platform: string; ram: string; ssd: string; rgb_case: boolean;
  first_seen: string | null; last_seen: string | null;
  price_history: { date: string; price: number }[]; price_drops: number;
  status: string; days_on_market: number; days_to_sell: number; source: string;
}

export interface Part {
  slot: string; name: string; price: number; seller?: string;
  is_new?: boolean; listing_id?: number | null; url?: string;
  bundle_items?: string[]; score?: number;
}

export interface CompatIssue { level: 'ok' | 'warn' | 'error'; msg: string }

export interface Financials {
  parts_sum: number; unique_sellers: number; delivery: number; consumables: number;
  promo: number; commission: number; total_cost: number; sale_price_est: number;
  sale_days_est: number; sale_basis: string; net_profit: number; roi: number;
  score: number; compatibility: CompatIssue[];
}

export interface Build {
  id: number; name: string; status: string; parts: Part[];
  delivery_cost: number; consumables: number; promo: number;
  sale_price_est: number; sale_days_est: number; net_profit: number; roi: number; score: number;
  compatibility: CompatIssue[]; actual_costs: { name: string; amount: number; kind: string }[];
  actual_sale: number; created_at: string | null; sold_at: string | null;
}

export interface ScanState {
  running: boolean; stage: string; processed: number; total: number; found: number;
  started_at: string | null;
}

export interface Dashboard {
  capital_start: number; capital_goal: number; capital_now: number; free_cash: number;
  in_builds: number; month_profit: number; gold_count: number; gold_threshold: number;
  listings_count: number; hot: Listing[];
  top_combos: { combo: string; count: number; avg_days: number; avg_price: number }[];
  capital_history: { date: string; capital: number }[];
  scan: { components: ScanState; market: ScanState };
  ai_provider: string; ai_configured: boolean;
}

export interface MarketAnalytics {
  top_combos: { combo: string; count: number; avg_days: number; avg_price: number }[];
  segments: { segment: string; avg_days: number; sold: number; active: number }[];
  platforms: { platform: string; sold: number; active: number; avg_days: number }[];
  gpus: { gpu: string; sold: number; avg_days: number }[];
  total: number; sold: number; stale: number;
}

export interface Settings {
  capital_start: number; capital_goal: number; gold_threshold: number; sound_enabled: boolean;
  telegram_token: string; telegram_chat_id: string;
  ai_provider: string; ai_api_key: string; ai_model: string; ai_base_url: string;
  ai_rpm: number; ai_batch_size: number;
  scan_min_listings: number; scan_profile: string; scan_price_min: number; scan_price_max: number;
  scan_delivery_only: boolean; scan_region: string;
  market_price_min: number; market_price_max: number;
  delivery_cost: number; consumables_cost: number; promo_budget: number;
  stopwords: string[]; hide_risky: boolean;
  [k: string]: unknown;
}

export interface StorePriceRow {
  id: number; model_key: string; name: string; category: string; price: number;
  source: string; updated_at: string | null;
}

export const CATEGORIES = ['Усі', 'Комплекти', 'GPU', 'CPU', 'Материнські плати', 'RAM', 'SSD', 'Блоки живлення', 'Корпуси', 'Охолодження']
export const SCAN_CATEGORIES = ['GPU', 'CPU', 'Материнські плати', 'Комплекти', 'RAM', 'SSD', 'Блоки живлення', 'Корпуси', 'Охолодження']
export const SLOTS = ['CPU', 'GPU', 'Материнська плата', 'RAM', 'SSD', 'Блок живлення', 'Корпус', 'Охолодження']

export const fmt = (n: number | undefined | null) =>
  (n ?? 0).toLocaleString('uk-UA', { maximumFractionDigits: 0 })

export const PC_STATUS: Record<string, { label: string; cls: string }> = {
  active: { label: 'Активне', cls: 'bg-sky-500/10 text-sky-400 border border-sky-500/30' },
  sold_fast: { label: 'Ймовірно продано · швидко', cls: 'bg-mint/10 text-mint border border-mint/30' },
  sold_slow: { label: 'Продано · повільно', cls: 'bg-soft/10 text-soft border border-edge' },
  price_dropped: { label: 'Ціна впала', cls: 'bg-amberx/10 text-amberx border border-amberx/30' },
  stale: { label: 'Неліквід / зависло', cls: 'bg-danger/10 text-danger border border-danger/30' },
}

export const BUILD_STATUS: Record<string, string> = {
  draft: 'Чернетка', purchasing: 'Закупівля', assembling: 'Збірка / Тести',
  on_sale: 'На продажі', shipping: 'В дорозі', sold: 'Продано',
}
