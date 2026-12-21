import type { Locks, Product } from '../api/types'

export const t = (kg: number) => `${(kg / 1000).toFixed(1)} t`
export const gbp = (n: number) => `£${Math.round(n).toLocaleString('en-GB')}`
export const num = (n: number, d = 0) => n.toLocaleString('en-GB', { maximumFractionDigits: d, minimumFractionDigits: d })

export const PRODUCT_COLOUR: Record<Product, string> = { LIN: '#1d7fc4', LOX: '#16a37f', LAR: '#8a55d6' }
export const PRODUCT_NAME: Record<Product, string> = { LIN: 'Liquid nitrogen', LOX: 'Liquid oxygen', LAR: 'Liquid argon' }

// distinct, colour-blind-friendlier route colours
const ROUTE_COLOURS = ['#1d7fc4', '#e0782b', '#16a37f', '#c43b6a', '#8a55d6', '#b38b00', '#0f9fb0', '#6b7a8f', '#d94f3d', '#3f8f3a']
export function routeColour(i: number) {
  return ROUTE_COLOURS[i % ROUTE_COLOURS.length]
}

export type Urgency = 'critical' | 'soon' | 'watch' | 'ok'

/** Urgency band from the P90 days-to-safety-stock. */
export function urgency(days: number | null): Urgency {
  if (days === null) return 'ok'
  if (days < 1) return 'critical'
  if (days < 2.5) return 'soon'
  if (days < 5) return 'watch'
  return 'ok'
}

export const URGENCY_COLOUR: Record<Urgency, string> = {
  critical: '#d43c2f',
  soon: '#f08c00',
  watch: '#d4b106',
  ok: '#2f9e6b',
}

export const URGENCY_LABEL: Record<Urgency, string> = {
  critical: 'Safety stock within 24 h',
  soon: 'Within 2.5 days',
  watch: 'Within 5 days',
  ok: 'Comfortable',
}

export const emptyLocks = (): Locks => ({ force_day: {}, exclude: [], pin: {} })

/** Apply one planner action, keeping a customer in at most one lock type. */
export function applyLock(locks: Locks, cid: string, action: { kind: 'force'; day: number } | { kind: 'exclude' } | { kind: 'pin'; day: number; tanker: string } | { kind: 'clear' }): Locks {
  const force_day = { ...locks.force_day }
  const pin = { ...locks.pin }
  let exclude = locks.exclude.filter((c) => c !== cid)
  delete force_day[cid]
  delete pin[cid]
  if (action.kind === 'force') force_day[cid] = action.day
  if (action.kind === 'exclude') exclude = [...exclude, cid]
  if (action.kind === 'pin') pin[cid] = [action.day, action.tanker]
  return { force_day, exclude, pin }
}

export function lockCount(l: Locks) {
  return Object.keys(l.force_day).length + l.exclude.length + Object.keys(l.pin).length
}

export function pctChange(a: number, b: number) {
  if (!a) return 0
  return ((b - a) / a) * 100
}

/** "HH:MM" -> minutes */
export function mins(hhmm: string) {
  const [h, m] = hhmm.split(':').map(Number)
  return h * 60 + m
}
