import { createContext, useCallback, useContext, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import type { Locks, Plan } from '../api/types'
import { emptyLocks } from './format'

interface PlanState {
  plan: Plan | null
  baseline: Plan | null
  locks: Locks
  unavailable: [number, string][]
  horizon: number
  running: boolean
  error: string | null
  setLocks: (l: Locks) => void
  setUnavailable: (u: [number, string][]) => void
  setHorizon: (h: number) => void
  run: (opts?: { locks?: Locks; unavailable?: [number, string][]; horizon?: number }) => Promise<void>
}

const Ctx = createContext<PlanState | null>(null)

/** Shared plan state so the Plan, Overview and Method screens show the same run. */
export function PlanProvider({ children }: { children: ReactNode }) {
  const [plan, setPlan] = useState<Plan | null>(null)
  const [baseline, setBaseline] = useState<Plan | null>(null)
  const [locks, setLocks] = useState<Locks>(emptyLocks())
  const [unavailable, setUnavailable] = useState<[number, string][]>([])
  const [horizon, setHorizon] = useState(3)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const run = useCallback(
    async (opts?: { locks?: Locks; unavailable?: [number, string][]; horizon?: number }) => {
      const l = opts?.locks ?? locks
      const u = opts?.unavailable ?? unavailable
      const h = opts?.horizon ?? horizon
      setRunning(true)
      setError(null)
      try {
        const [p, b] = await Promise.all([
          api.plan({ policy: 'alns', horizon: h, locks: l, unavailable: u }),
          api.plan({ policy: 'baseline', horizon: h, locks: l, unavailable: u }),
        ])
        setPlan(p)
        setBaseline(b)
      } catch (e) {
        setError((e as Error).message)
      } finally {
        setRunning(false)
      }
    },
    [locks, unavailable, horizon],
  )

  return (
    <Ctx.Provider value={{ plan, baseline, locks, unavailable, horizon, running, error, setLocks, setUnavailable, setHorizon, run }}>
      {children}
    </Ctx.Provider>
  )
}

export function usePlan() {
  const v = useContext(Ctx)
  if (!v) throw new Error('usePlan outside PlanProvider')
  return v
}
