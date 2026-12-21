import type { Benchmarks, NetworkInfo, Plan, PlanRequest, Tank, TwinResult } from './types'

// Relative URLs: the app is served at <base>/ and the API at <base>/api.
async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`api/${path}`, { headers: { 'Content-Type': 'application/json' }, ...init })
  if (!r.ok) {
    let detail = r.statusText
    try {
      const j = await r.json()
      detail = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail)
    } catch {
      /* keep status text */
    }
    throw new Error(detail)
  }
  return r.json() as Promise<T>
}

export const api = {
  network: () => req<NetworkInfo>('network'),
  tanks: () => req<Tank[]>('tanks'),
  plan: (body: PlanRequest) => req<Plan>('plan', { method: 'POST', body: JSON.stringify(body) }),
  twin: (scenario: string) => req<TwinResult>(`twin/${scenario}`),
  runTwin: (scenario: string) => req<TwinResult>('twin', { method: 'POST', body: JSON.stringify({ scenario }) }),
  scenarios: () => req<Record<string, string>>('twin/scenarios'),
  benchmarks: () => req<Benchmarks>('benchmarks'),
  ask: (question: string, plan_id: string) =>
    req<{ answer: string; engine: string }>('assistant', { method: 'POST', body: JSON.stringify({ question, plan_id }) }),
}
