import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { AlertTriangle, Coffee, Lock, RefreshCw, RotateCcw, Truck, X } from 'lucide-react'
import { useState } from 'react'
import { api } from '../api/client'
import type { Locks, Route, Stop } from '../api/types'
import { Assistant } from '../components/Assistant'
import { EstateMap } from '../components/EstateMap'
import { Gantt } from '../components/Gantt'
import { Delta, ErrorBox, PageHead, Section, Spinner, Stat } from '../components/ui'
import { applyLock, emptyLocks, gbp, lockCount, num, PRODUCT_COLOUR, routeColour, t as tonnes } from '../lib/format'
import { usePlan } from '../lib/planStore'

export function PlanPage() {
  const tanks = useQuery({ queryKey: ['tanks'], queryFn: api.tanks })
  const net = useQuery({ queryKey: ['network'], queryFn: api.network })
  const { plan, baseline, locks, unavailable, horizon, running, error, setLocks, setUnavailable, setHorizon, run } = usePlan()
  const [day, setDay] = useState(0)
  const [focus, setFocus] = useState<string | null>(null)

  if (!tanks.data || !net.data) return <Spinner />

  const act = (cid: string, a: Parameters<typeof applyLock>[2]) => {
    const l = applyLock(locks, cid, a)
    setLocks(l)
    run({ locks: l })
  }
  const toggleTanker = (tid: string) => {
    const off = unavailable.some(([, t]) => t === tid)
    const u: [number, string][] = off ? unavailable.filter(([, t]) => t !== tid) : [...unavailable, ...Array.from({ length: horizon }, (_, d) => [d, tid] as [number, string])]
    setUnavailable(u)
  }
  const d = plan?.days[Math.min(day, (plan?.days.length ?? 1) - 1)]

  return (
    <div className="space-y-5">
      <PageHead
        title="Delivery plan"
        action={
          <button className="btn-primary" onClick={() => run()} disabled={running}>
            <RefreshCw size={16} className={clsx(running && 'animate-spin')} /> {running ? 'Optimising…' : plan ? 'Re-optimise' : 'Optimise'}
          </button>
        }
      >
        A rolling plan: day 1 is committed, later days are provisional and re-planned tomorrow with fresh telemetry. The
        optimiser decides which tanks get a drop, on which day, which tanker and how much (fill to 90%), within access
        windows, shift length, the 4 h 30 driving break rule and tanker/site compatibility.
      </PageHead>

      <Section title="Planner controls" subtitle="Your decisions are hard constraints: the optimiser plans around them.">
        <div className="flex flex-wrap gap-x-8 gap-y-3 items-start">
          <label className="text-sm">
            <div className="label mb-1">Horizon</div>
            <select aria-label="Horizon" value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} className="rounded-lg border border-line px-2 py-1.5">
              {[2, 3, 4, 5].map((h) => <option key={h} value={h}>{h} days</option>)}
            </select>
          </label>
          <div>
            <div className="label mb-1">Tankers off the road (whole horizon)</div>
            <div className="flex flex-wrap gap-1.5">
              {net.data.tankers.map((t) => {
                const off = unavailable.some(([, x]) => x === t.id)
                return (
                  <button
                    key={t.id}
                    onClick={() => toggleTanker(t.id)}
                    aria-pressed={off}
                    className={clsx('chip border', off ? 'bg-danger-soft text-danger border-danger/30 line-through' : 'bg-white border-line text-ink')}
                    title={`${t.product} ${t.vehicle}, ${num(t.capacity_kg)} kg, depot ${t.depot}`}
                  >
                    <Truck size={12} style={{ color: PRODUCT_COLOUR[t.product] }} /> {t.id}
                  </button>
                )
              })}
            </div>
          </div>
          <div className="min-w-64">
            <div className="label mb-1">Overrides ({lockCount(locks)})</div>
            <LockList locks={locks} onClear={(cid) => act(cid, { kind: 'clear' })} />
            {lockCount(locks) > 0 && (
              <button className="text-xs underline text-ink-soft mt-1" onClick={() => { setLocks(emptyLocks()); run({ locks: emptyLocks() }) }}>
                <RotateCcw size={11} className="inline" /> clear all
              </button>
            )}
          </div>
        </div>
      </Section>

      {error && <ErrorBox error={error} />}
      {!plan && !running && (
        <div className="card p-10 text-center">
          <p className="text-ink-soft mb-4">No plan yet. The optimiser takes about 6 seconds; the baseline runs alongside it for comparison.</p>
          <button className="btn-primary" onClick={() => run()}>Optimise the next {horizon} days</button>
        </div>
      )}
      {running && !plan && <div className="card p-10 flex justify-center"><Spinner label="Running adaptive large neighbourhood search…" /></div>}

      {plan && d && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-7 gap-3">
            <Stat label="Deliveries" value={plan.kpis.deliveries} sub={`${plan.candidates.must} tanks need a drop in the horizon`} />
            <Stat label="Tonnes" value={num(plan.kpis.tonnes, 1)} sub={`${plan.kpis.tanker_days} tanker-days`} />
            <Stat label="Km per tonne" value={plan.kpis.km_per_tonne ?? '–'} sub={baseline?.days[0] && <>day 1 vs baseline <Delta a={baseline.days[0].kpis.km_per_tonne ?? 0} b={plan.days[0].kpis.km_per_tonne ?? 0} /></>} />
            <Stat label="Cost per tonne" value={`£${plan.kpis.cost_per_tonne ?? '–'}`} sub={baseline?.days[0] && <>day 1 vs baseline <Delta a={baseline.days[0].kpis.cost_per_tonne ?? 0} b={plan.days[0].kpis.cost_per_tonne ?? 0} /></>} />
            <Stat label="Driver hours" value={plan.kpis.driver_hours} sub={`${plan.kpis.reloads} depot reloads`} />
            <Stat label="CO₂ (est.)" value={`${num(plan.kpis.co2_kg / 1000, 1)} t`} sub="0.95 kg/km loaded HGV" />
            <Stat label="Unserved, needed" value={plan.unassigned.filter((u) => u.must).length} sub={`${plan.kpis.risk_flags} stops at P90 risk`} tone={plan.unassigned.some((u) => u.must) ? 'bad' : 'good'} />
          </div>

          <div className="flex gap-1" role="tablist">
            {plan.days.map((x, i) => (
              <button key={x.day} role="tab" aria-selected={i === day} onClick={() => setDay(i)} className={clsx('rounded-lg px-4 py-2 text-sm font-medium', i === day ? 'bg-night text-white' : 'bg-white border border-line hover:bg-frost')}>
                {x.label} <span className="opacity-70 font-normal">· {x.kpis.deliveries} drops{i === 0 ? ' · committed' : ' · provisional'}</span>
              </button>
            ))}
          </div>

          <div className="grid xl:grid-cols-[1.1fr_1fr] gap-5">
            <div className="space-y-5">
              <Section title={`${d.label}: routes`} subtitle={`${d.kpis.km} km · ${d.kpis.tonnes} t · ${gbp(d.kpis.cost_gbp)} · lines are straight; costs use road distances`}>
                <EstateMap tanks={tanks.data} depots={net.data.depots} routes={d.routes} highlight={focus} onSelect={setFocus} height={420} />
              </Section>
              <Section title="Tanker timelines" subtitle="Unload blocks across the 06:00–19:00 shift; the thin line marks the return to depot.">
                <Gantt routes={d.routes} />
              </Section>
              <Assistant plan={plan} />
            </div>
            <div className="space-y-3">
              {d.routes.map((r, i) => (
                <RouteCard key={r.tanker_id} r={r} colour={routeColour(i)} day={d.day} horizon={plan.days.length} focus={focus} onFocus={setFocus} onAct={act} />
              ))}
              {d.routes.length === 0 && <div className="card p-6 text-sm text-ink-soft">No deliveries planned on this day.</div>}
              <Unassigned plan={plan} horizon={plan.days.length} onAct={act} />
            </div>
          </div>
        </>
      )}
    </div>
  )
}

function RouteCard({ r, colour, day, horizon, focus, onFocus, onAct }: { r: Route; colour: string; day: number; horizon: number; focus: string | null; onFocus: (id: string) => void; onAct: (cid: string, a: Parameters<typeof applyLock>[2]) => void }) {
  return (
    <div className="card overflow-hidden" data-testid="route-card">
      <div className="flex items-center gap-3 px-4 py-2.5 border-b border-line" style={{ borderLeft: `5px solid ${colour}` }}>
        <Truck size={18} style={{ color: PRODUCT_COLOUR[r.product] }} />
        <div>
          <div className="font-semibold text-sm">{r.tanker_id} <span className="font-normal text-ink-soft">· {r.product} {r.vehicle} {tonnes(r.capacity_kg)} · depot {r.depot}</span></div>
          <div className="text-xs text-ink-soft">{r.start}–{r.end} · {r.km} km · drive {r.drive_h} h · {tonnes(r.delivered_kg)} delivered · {r.reloads} reload{r.reloads === 1 ? '' : 's'} · {r.breaks} break{r.breaks === 1 ? '' : 's'}</div>
        </div>
      </div>
      <ol>
        {r.stops.map((s) => (
          <StopRow key={s.customer_id} s={s} tanker={r.tanker_id} day={day} horizon={horizon} active={focus === s.customer_id} onFocus={onFocus} onAct={onAct} />
        ))}
      </ol>
    </div>
  )
}

function StopRow({ s, tanker, day, horizon, active, onFocus, onAct }: { s: Stop; tanker: string; day: number; horizon: number; active: boolean; onFocus: (id: string) => void; onAct: (cid: string, a: Parameters<typeof applyLock>[2]) => void }) {
  return (
    <li className={clsx('px-4 py-2.5 border-t border-line first:border-t-0 text-sm', active && 'bg-brand-soft')} onMouseEnter={() => onFocus(s.customer_id)}>
      {(s.reload_before || s.break_before) && (
        <div className="text-[11px] text-ink-soft mb-1 flex gap-3">
          {s.reload_before && <span>↺ reload at depot first</span>}
          {s.break_before && <span><Coffee size={11} className="inline" /> 45 min driver break</span>}
        </div>
      )}
      <div className="flex items-start gap-3">
        <span className="font-display font-semibold text-ink-soft w-5">{s.seq}</span>
        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-medium">{s.customer_id}</span>
            <span className="text-ink-soft truncate">{s.name}</span>
            {s.priority === 'critical' && <span className="chip bg-danger-soft text-danger">hospital</span>}
            {s.must ? <span className="chip bg-amber-soft text-warn-ink">needed</span> : <span className="chip bg-good-soft text-good">early drop</span>}
            {s.pinned && <span className="chip bg-brand-soft text-brand"><Lock size={10} /> pinned</span>}
            {s.p90_below_safety && <span className="chip bg-danger-soft text-danger"><AlertTriangle size={10} /> P90 below safety on arrival</span>}
          </div>
          <div className="text-xs text-ink-soft mt-0.5">
            Arrive {s.arrive}, unload {s.start}–{s.depart} · <b className="text-ink">{num(s.qty_kg)} kg</b> · {s.level_before_pct}% → {s.level_after_pct}%
          </div>
          <div className="text-xs mt-1">{s.why}</div>
        </div>
        <select
          aria-label={`Action for ${s.customer_id}`}
          className="rounded-md border border-line text-xs px-1.5 py-1 bg-white"
          value=""
          onChange={(e) => {
            const v = e.target.value
            if (v === 'pin') onAct(s.customer_id, { kind: 'pin', day, tanker })
            else if (v === 'exclude') onAct(s.customer_id, { kind: 'exclude' })
            else if (v.startsWith('day')) onAct(s.customer_id, { kind: 'force', day: Number(v.slice(3)) })
          }}
        >
          <option value="">Overrule…</option>
          <option value="pin">Pin to {tanker}, this day</option>
          {Array.from({ length: horizon }, (_, i) => i).filter((i) => i !== day).map((i) => <option key={i} value={`day${i}`}>Move to day {i + 1}</option>)}
          <option value="exclude">Take out of this plan</option>
        </select>
      </div>
    </li>
  )
}

function Unassigned({ plan, horizon, onAct }: { plan: NonNullable<ReturnType<typeof usePlan>['plan']>; horizon: number; onAct: (cid: string, a: Parameters<typeof applyLock>[2]) => void }) {
  const must = plan.unassigned.filter((u) => u.must)
  const opt = plan.unassigned.filter((u) => !u.must)
  return (
    <Section title="Not in this plan" subtitle={`${must.length} needed but unplaced · ${opt.length} considered for an early drop and left for later`}>
      <ul className="space-y-2 text-sm max-h-80 overflow-auto">
        {[...must, ...opt].map((u) => (
          <li key={u.customer_id} className={clsx('rounded-lg px-3 py-2', u.must ? 'bg-danger-soft' : 'bg-frost')}>
            <div className="flex items-center gap-2">
              <b>{u.customer_id}</b> <span className="text-ink-soft truncate">{u.name}</span>
              <select aria-label={`Force ${u.customer_id}`} className="ml-auto rounded-md border border-line text-xs px-1.5 py-1 bg-white" value="" onChange={(e) => onAct(u.customer_id, { kind: 'force', day: Number(e.target.value) })}>
                <option value="">Force onto…</option>
                {Array.from({ length: horizon }, (_, i) => <option key={i} value={i}>day {i + 1}</option>)}
              </select>
            </div>
            <div className="text-xs text-ink-soft mt-0.5">{u.reason}</div>
          </li>
        ))}
      </ul>
    </Section>
  )
}

function LockList({ locks, onClear }: { locks: Locks; onClear: (cid: string) => void }) {
  const items = [
    ...Object.entries(locks.force_day).map(([c, d]) => [c, `forced to day ${d + 1}`]),
    ...locks.exclude.map((c) => [c, 'taken out']),
    ...Object.entries(locks.pin).map(([c, [d, t]]) => [c, `pinned to ${t}, day ${d + 1}`]),
  ]
  if (!items.length) return <div className="text-xs text-ink-soft">None. Use “Overrule…” on any stop.</div>
  return (
    <div className="flex flex-wrap gap-1.5">
      {items.map(([c, l]) => (
        <span key={c} className="chip bg-brand-soft text-brand">
          {c} {l}
          <button aria-label={`Clear override for ${c}`} onClick={() => onClear(c)}><X size={11} /></button>
        </span>
      ))}
    </div>
  )
}
