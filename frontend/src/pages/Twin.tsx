import { useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { Play } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api/client'
import type { TwinSummary } from '../api/types'
import { Delta, ErrorBox, PageHead, Section, Spinner } from '../components/ui'
import { gbp, num } from '../lib/format'

const ROWS: [keyof TwinSummary, string, (v: number) => string, boolean][] = [
  ['runout_tank_days', 'Tank run-outs (tank-days)', (v) => num(v), true],
  ['below_safety_tank_days', 'Below safety stock (tank-days)', (v) => num(v), true],
  ['short_kg', 'Gas short at customers (kg)', (v) => num(v), true],
  ['cost_per_tonne', 'Transport cost per tonne', (v) => `£${v}`, true],
  ['km_per_tonne', 'Km per tonne (logistic ratio)', (v) => v.toFixed(2), true],
  ['km', 'Km driven', (v) => num(v), true],
  ['cost_gbp', 'Fleet cost', (v) => gbp(v), true],
  ['tonnes', 'Tonnes delivered', (v) => num(v, 1), false],
  ['deliveries', 'Deliveries', (v) => num(v), true],
  ['driver_hours', 'Driver hours', (v) => num(v), true],
  ['overtime_hours', 'Overtime hours (late returns)', (v) => num(v, 1), true],
  ['co2_t', 'CO₂ (t, estimate)', (v) => num(v, 1), true],
]

export function Twin() {
  const scen = useQuery({ queryKey: ['scenarios'], queryFn: api.scenarios })
  const [s, setS] = useState('base')
  const qc = useQueryClient()
  const q = useQuery({
    queryKey: ['twin', s],
    queryFn: () => api.twin(s),
    refetchInterval: (query) => (query.state.data?.status === 'running' ? 1500 : false),
  })
  const [live, setLive] = useState(false)
  useEffect(() => { if (q.data?.status === 'done') setLive(false) }, [q.data?.status])

  const rerun = async () => {
    setLive(true)
    await api.runTwin(s)
    qc.invalidateQueries({ queryKey: ['twin', s] })
  }
  const data = q.data
  const done = data?.status === 'done' && data.baseline && data.alns
  const series = done
    ? data.baseline!.days.map((b, i) => {
        const a = data.alns!.days[i]
        const cum = (arr: NonNullable<typeof data.alns>["days"], k: 'runouts' | 'below_safety') => arr.slice(0, i + 1).reduce((x, d) => x + d[k], 0)
        return {
          day: i + 1,
          'Re-order point km': b.km, 'CryoRoute km': a.km,
          'Re-order point run-outs': cum(data.baseline!.days, 'runouts'), 'CryoRoute run-outs': cum(data.alns!.days, 'runouts'),
          'Re-order point lowest tank %': b.min_level_pct, 'CryoRoute lowest tank %': a.min_level_pct,
          out: a.tankers_out.join(', '),
        }
      })
    : []

  return (
    <div className="space-y-5">
      <PageHead
        title="Digital twin: test a policy before it touches a tank"
        action={
          <button className="btn-ghost" onClick={rerun} disabled={live || data?.status === 'running'}>
            <Play size={15} /> Re-run this scenario live
          </button>
        }
      >
        28 simulated days. Every morning each policy sees only telemetry, plans, and commits day 1. The twin then drives that
        day with hidden true demand, noisy road times and random tanker defects. Both policies face exactly the same random
        draws, so the difference is the policy and not luck.
      </PageHead>

      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Scenario">
        {Object.entries(scen.data ?? { base: 'Normal month' }).map(([k, label]) => (
          <button key={k} role="tab" aria-selected={k === s} onClick={() => setS(k)} className={clsx('rounded-lg px-3.5 py-2 text-sm', k === s ? 'bg-night text-white' : 'bg-white border border-line hover:bg-frost')}>
            {label}
          </button>
        ))}
      </div>

      {q.isError && <ErrorBox error={q.error} />}
      {(data?.status === 'running' || live) && !done && <div className="card p-6"><Spinner label={`Simulating… ${data?.progress ?? 0}%`} /></div>}
      {data?.status === 'missing' && <div className="card p-6 text-sm">Not simulated yet. Press “Re-run this scenario live” (about 30 seconds).</div>}
      {data?.status === 'error' && <ErrorBox error={data.error} />}

      {done && (
        <div className="grid xl:grid-cols-[0.9fr_1.1fr] gap-5">
          <Section title={data.label ?? s} subtitle="Totals over 28 days. Green means CryoRoute did better.">
            <table className="w-full text-sm" data-testid="twin-table">
              <thead>
                <tr className="text-xs text-ink-soft text-left"><th className="font-medium py-1">Measure</th><th className="font-medium">Re-order point</th><th className="font-medium">CryoRoute</th><th /></tr>
              </thead>
              <tbody className="[&_tr]:border-t [&_tr]:border-line [&_td]:py-1.5">
                {ROWS.map(([k, label, f, lower]) => (
                  <tr key={k}>
                    <td>{label}</td>
                    <td>{f(data.baseline!.summary[k])}</td>
                    <td className="font-medium">{f(data.alns!.summary[k])}</td>
                    <td className="text-right">{data.baseline!.summary[k] ? <Delta a={data.baseline!.summary[k]} b={data.alns!.summary[k]} lowerIsBetter={lower} /> : null}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="text-xs text-ink-soft mt-3">
              Costs use stated assumptions (£1.65/km, £32/driver-hour, £140 per tanker-day). Synthetic estate. A run-out is a tank-day on which the level hit zero.
            </p>
          </Section>
          <div className="space-y-5">
            <Section title="Cumulative run-outs">
              <Chart data={series} keys={['Re-order point run-outs', 'CryoRoute run-outs']} />
            </Section>
            <Section title="Km driven per day">
              <div className="h-52">
                <ResponsiveContainer>
                  <BarChart data={series} margin={{ left: 4, right: 8 }}>
                    <CartesianGrid stroke="#e7eef5" vertical={false} />
                    <XAxis dataKey="day" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} width={40} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="Re-order point km" fill="#a9b8c9" />
                    <Bar dataKey="CryoRoute km" fill="#1d6fa3" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Section>
            <Section title="Lowest tank level in the estate each day (%)">
              <Chart data={series} keys={['Re-order point lowest tank %', 'CryoRoute lowest tank %']} />
            </Section>
          </div>
        </div>
      )}
      {!data && <Spinner />}
    </div>
  )
}

function Chart({ data, keys }: { data: Record<string, number | string>[]; keys: [string, string] }) {
  return (
    <div className="h-52">
      <ResponsiveContainer>
        <LineChart data={data} margin={{ left: 4, right: 8 }}>
          <CartesianGrid stroke="#e7eef5" vertical={false} />
          <XAxis dataKey="day" tick={{ fontSize: 11 }} />
          <YAxis tick={{ fontSize: 11 }} width={40} />
          <Tooltip />
          <Legend wrapperStyle={{ fontSize: 12 }} />
          <Line type="monotone" dataKey={keys[0]} stroke="#8a99ab" strokeWidth={2} dot={false} />
          <Line type="monotone" dataKey={keys[1]} stroke="#1d6fa3" strokeWidth={2.5} dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
