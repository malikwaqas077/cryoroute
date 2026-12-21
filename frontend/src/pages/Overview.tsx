import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Sparkles } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { EstateMap, UrgencyLegend } from '../components/EstateMap'
import { Delta, ErrorBox, PageHead, Section, Spinner, Stat } from '../components/ui'
import { gbp, num } from '../lib/format'
import { usePlan } from '../lib/planStore'

const STEPS = [
  { to: '/tanks', title: 'Read the tanks', text: 'Every tank has a forecast with a P10–P90 band and a run-out time. Open the most urgent one.' },
  { to: '/plan', title: 'Plan three days', text: 'The optimiser chooses who gets a drop, when, how much and on which tanker, and says why for every stop.' },
  { to: '/plan', title: 'Overrule it', text: 'Force a drop, take a site out or put a tanker off the road, then re-optimise around your decision.' },
  { to: '/twin', title: 'Stress-test the policy', text: 'Run 28 simulated days with demand surges, breakdowns and winter roads against a re-order-point rule.' },
  { to: '/plan', title: 'Ask the assistant', text: 'Ask in plain English why a tank is on a route, or where the risk sits.' },
]

export function Overview() {
  const tanks = useQuery({ queryKey: ['tanks'], queryFn: api.tanks })
  const net = useQuery({ queryKey: ['network'], queryFn: api.network })
  const twin = useQuery({ queryKey: ['twin', 'base'], queryFn: () => api.twin('base') })
  const { plan, baseline, run, running } = usePlan()
  const nav = useNavigate()

  if (tanks.isError) return <ErrorBox error={tanks.error} />
  if (!tanks.data || !net.data) return <Spinner label="Loading the tank estate…" />

  const T = tanks.data
  const due3 = T.filter((t) => t.runout_p90_days !== null && t.runout_p90_days < 3).length
  const due1 = T.filter((t) => t.runout_p90_days !== null && t.runout_p90_days < 1).length
  const hosp = T.filter((t) => t.priority === 'critical')
  const hospWatch = hosp.filter((t) => t.runout_p90_days !== null && t.runout_p90_days < 3).length
  const mapeM = T.reduce((a, t) => a + t.mape_model, 0) / T.length
  const mapeN = T.reduce((a, t) => a + t.mape_naive, 0) / T.length
  const tw = twin.data?.status === 'done' ? twin.data : null
  const d0 = plan?.days[0]?.kpis
  const b0 = baseline?.days[0]?.kpis

  return (
    <div className="space-y-5">
      <PageHead
        title="Bulk gas deliveries: who needs a drop, when, and on which tanker"
        action={
          <button className="btn-primary" onClick={() => run().then(() => nav('/plan'))} disabled={running}>
            <Sparkles size={16} /> {running ? 'Optimising…' : 'Plan the next 3 days'}
          </button>
        }
      >
        CryoRoute turns tank telemetry into a delivery plan for a vendor-managed bulk gas estate. It forecasts each tank's use,
        solves the inventory routing problem with adaptive large neighbourhood search, explains every decision and lets
        the planner overrule it. A digital twin tests the policy before it touches a real tank.
      </PageHead>

      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
        <Stat label="Tanks on telemetry" value={T.length} sub={`${net.data.tankers.length} tankers · 2 depots`} />
        <Stat label="Need a drop in 3 days" value={due3} sub="P90 forecast reaches safety stock" tone="warn" />
        <Stat label="Within 24 hours" value={due1} sub="must go on today's plan" tone={due1 ? 'bad' : 'good'} />
        <Stat label="Hospitals on watch" value={`${hospWatch} / ${hosp.length}`} sub="medical oxygen, weighted ×3" />
        <Stat label="Forecast error (MAPE)" value={`${(mapeM * 100).toFixed(1)}%`} sub={`naive 7-day average: ${(mapeN * 100).toFixed(1)}%`} tone="good" />
        <Stat label="Twin: run-outs in 28 days" value={tw ? `${tw.alns!.summary.runout_tank_days} vs ${tw.baseline!.summary.runout_tank_days}` : '…'} sub="CryoRoute vs re-order point" tone="good" />
      </div>

      <div className="grid lg:grid-cols-[1.45fr_1fr] gap-5">
        <Section title="The estate this morning" subtitle={<UrgencyLegend />}>
          <EstateMap tanks={T} depots={net.data.depots} onSelect={(id) => nav(`/tanks/${id}`)} />
        </Section>

        <div className="space-y-5">
          <Section title="Day 1 plan: CryoRoute vs re-order point" subtitle="Same telemetry, same fleet, same rules. The baseline plans one day at a time, nearest site first.">
            {!d0 || !b0 ? (
              <div className="text-sm text-ink-soft space-y-3">
                <p>Run the optimiser to compare it with the rule many planners use: any tank below safety stock plus a day's use goes on today's list.</p>
                <button className="btn-ghost" onClick={() => run()} disabled={running}>
                  {running ? <Spinner label="Optimising (≈ 6 s)…" /> : 'Run both policies'}
                </button>
              </div>
            ) : (
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-ink-soft text-xs">
                    <th className="font-medium py-1">Day 1</th>
                    <th className="font-medium">Re-order point</th>
                    <th className="font-medium">CryoRoute</th>
                    <th />
                  </tr>
                </thead>
                <tbody className="[&_td]:py-1.5 [&_tr]:border-t [&_tr]:border-line">
                  <tr><td>Deliveries</td><td>{b0.deliveries}</td><td>{d0.deliveries}</td><td /></tr>
                  <tr><td>Tonnes delivered</td><td>{b0.tonnes}</td><td>{d0.tonnes}</td><td><Delta a={b0.tonnes} b={d0.tonnes} lowerIsBetter={false} /></td></tr>
                  <tr><td>Km per tonne</td><td>{b0.km_per_tonne}</td><td>{d0.km_per_tonne}</td><td><Delta a={b0.km_per_tonne ?? 0} b={d0.km_per_tonne ?? 0} /></td></tr>
                  <tr><td>Cost per tonne</td><td>£{b0.cost_per_tonne}</td><td>£{d0.cost_per_tonne}</td><td><Delta a={b0.cost_per_tonne ?? 0} b={d0.cost_per_tonne ?? 0} /></td></tr>
                  <tr><td>Stops at risk (P90)</td><td>{b0.risk_flags}</td><td>{d0.risk_flags}</td><td /></tr>
                </tbody>
              </table>
            )}
            {d0 && b0 && <p className="text-xs text-ink-soft mt-2">CryoRoute makes fewer, fuller drops today and moves tanks that can wait to days 2–3, so day-1 tonnes are lower by design. The 28-day twin below is the fair comparison.</p>}
          </Section>

          {tw && (
            <Section title="28-day digital twin, normal month" subtitle="Both policies face identical demand, traffic and breakdown draws.">
              <div className="grid grid-cols-3 gap-2 text-center">
                {[
                  ['Cost / tonne', `£${tw.baseline!.summary.cost_per_tonne}`, `£${tw.alns!.summary.cost_per_tonne}`],
                  ['Km driven', num(tw.baseline!.summary.km), num(tw.alns!.summary.km)],
                  ['Tank run-outs', tw.baseline!.summary.runout_tank_days, tw.alns!.summary.runout_tank_days],
                ].map(([l, a, b]) => (
                  <div key={l as string} className="rounded-lg bg-frost px-2 py-2">
                    <div className="label">{l}</div>
                    <div className="text-xs text-ink-soft mt-1 line-through decoration-ink-soft/40">{a}</div>
                    <div className="font-display text-lg font-semibold text-good">{b}</div>
                  </div>
                ))}
              </div>
              <p className="text-xs text-ink-soft mt-2">
                Fleet cost {gbp(tw.baseline!.summary.cost_gbp)} → {gbp(tw.alns!.summary.cost_gbp)} for the month on synthetic data.{' '}
                <Link className="underline" to="/twin">Open the twin</Link>
              </p>
            </Section>
          )}
        </div>
      </div>

      <Section title="Try it in two minutes" subtitle="A guided path through the tool.">
        <ol className="grid md:grid-cols-5 gap-3">
          {STEPS.map((s, i) => (
            <li key={s.title}>
              <Link to={s.to} className="block h-full rounded-lg border border-line p-3 hover:border-brand hover:bg-frost transition-colors">
                <div className="flex items-center gap-2">
                  <span className="h-6 w-6 rounded-full bg-night text-ice text-xs flex items-center justify-center font-semibold">{i + 1}</span>
                  <span className="font-medium text-sm">{s.title}</span>
                  <ArrowRight size={14} className="ml-auto text-ink-soft" />
                </div>
                <p className="text-xs text-ink-soft mt-2">{s.text}</p>
              </Link>
            </li>
          ))}
        </ol>
      </Section>
    </div>
  )
}
