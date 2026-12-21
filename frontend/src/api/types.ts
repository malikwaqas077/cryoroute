export type Product = 'LIN' | 'LOX' | 'LAR'

export interface Kpis {
  deliveries: number
  tanker_days: number
  km: number
  tonnes: number
  km_per_tonne: number | null
  cost_gbp: number
  cost_per_tonne: number | null
  co2_kg: number
  driver_hours: number
  reloads: number
  risk_flags: number
}

export interface Stop {
  seq: number
  customer_id: string
  name: string
  lat: number
  lon: number
  arrive: string
  start: string
  depart: string
  qty_kg: number
  level_before_pct: number
  level_after_pct: number
  p90_below_safety: boolean
  reload_before: boolean
  break_before: boolean
  detour_km: number | null
  why: string
  must: boolean
  pinned: boolean
  priority: string
}

export interface Route {
  tanker_id: string
  product: Product
  vehicle: string
  depot: string
  depot_lat: number
  depot_lon: number
  capacity_kg: number
  start: string
  end: string
  km: number
  duty_h: number
  drive_h: number
  delivered_kg: number
  reloads: number
  breaks: number
  stops: Stop[]
}

export interface PlanDay {
  day: number
  label: string
  routes: Route[]
  kpis: Kpis
}

export interface Unassigned {
  customer_id: string
  name: string
  must: boolean
  reason: string
  runout_p90: string
}

export interface SearchStats {
  iterations: number
  seconds: number
  history: number[]
  weights_destroy: Record<string, number>
  weights_repair: Record<string, number>
  usage_destroy: Record<string, number>
  initial_cost: number
  best_cost: number
}

export interface Plan {
  plan_id: string
  policy: 'alns' | 'baseline'
  days: PlanDay[]
  unassigned: Unassigned[]
  kpis: Kpis
  stats: SearchStats | null
  candidates: { must: number; optional: number }
}

export interface Locks {
  force_day: Record<string, number>
  exclude: string[]
  pin: Record<string, [number, string]>
}

export interface PlanRequest {
  policy: 'alns' | 'baseline'
  horizon: number
  locks: Locks
  unavailable: [number, string][]
  seed?: number
  iterations?: number
}

export interface Tank {
  id: string
  name: string
  sector: string
  town: string
  lat: number
  lon: number
  product: Product
  capacity_kg: number
  safety_kg: number
  level_kg: number
  level_pct: number
  fill_target_kg: number
  access: string
  max_vehicle: string
  priority: string
  daily_use_kg: number
  runout_p90_days: number | null
  runout_p50_days: number | null
  runout_p90: string
  mape_model: number
  mape_naive: number
  history: number[]
  projection: { t: number; p50: number; p90: number; p10: number }[]
}

export interface Tanker {
  id: string
  depot: string
  product: Product
  capacity_kg: number
  vehicle: string
  shift: string
}

export interface NetworkInfo {
  matrix_source: string
  depots: { id: string; name: string; lat: number; lon: number }[]
  tankers: Tanker[]
  customers: number
  costs: Record<string, number>
  weekday0: number
  synthetic: boolean
}

export interface TwinSummary {
  km: number
  tonnes: number
  km_per_tonne: number
  cost_gbp: number
  cost_per_tonne: number
  deliveries: number
  driver_hours: number
  overtime_hours: number
  below_safety_tank_days: number
  runout_tank_days: number
  short_kg: number
  co2_t: number
}

export interface TwinDay {
  day: number
  km: number
  tonnes: number
  deliveries: number
  driver_hours: number
  overtime_min: number
  cost: number
  below_safety: number
  runouts: number
  short_kg: number
  min_level_pct: number
  tankers_out: string[]
}

export interface TwinResult {
  status: 'done' | 'running' | 'missing' | 'error'
  scenario: string
  label?: string
  progress?: number
  error?: string
  baseline?: { summary: TwinSummary; days: TwinDay[] }
  alns?: { summary: TwinSummary; days: TwinDay[] }
}

export interface Benchmarks {
  milp_gap: {
    rows: { instance: number; product: string; depot: string; stops: number; proven?: boolean; milp_obj: number; alns_obj: number; gap_pct: number; milp_s: number; alns_s: number }[]
    mean_gap_pct: number
    max_gap_pct: number
    optimal_found: number
    proven?: number
    time_limit_s?: number
  } | null
  operator_ablation: Record<'adaptive' | 'uniform', { mean: number; sd: number; runs: number[] }> | null
}
