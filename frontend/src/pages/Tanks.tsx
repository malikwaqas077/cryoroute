import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Area, Bar, BarChart, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api/client'
import type { Product, Tank } from '../api/types'
import { ErrorBox, PageHead, Section, Spinner } from '../components/ui'
import { num, PRODUCT_COLOUR, PRODUCT_NAME, t as tonnes, urgency, URGENCY_COLOUR, URGENCY_LABEL } from '../lib/format'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

export function Tanks() {
  const q = useQuery({ queryKey: ['tanks'], queryFn: api.tanks })
  const net = useQuery({ queryKey: ['network'], queryFn: api.network })
  const { id } = useParams()
  const nav = useNavigate()
  const [product, setProduct] = useState<Product | 'all'>('all')
  const [search, setSearch] = useState('')

  const rows = useMemo(() => {
    const list = (q.data ?? []).filter((t) => (product === 'all' || t.product === product) && `${t.id} ${t.name}`.toLowerCase().includes(search.toLowerCase()))
    return list.sort((a, b) => (a.runout_p90_days ?? 99) - (b.runout_p90_days ?? 99))
  }, [q.data, product, search])

  if (q.isError) return <ErrorBox error={q.error} />
  if (!q.data) return <Spinner />
  const sel = q.data.find((t) => t.id === id) ?? rows[0]

  return (
    <div>
      <PageHead title="Tanks and consumption forecasts">
        Each tank's daily use is forecast from 8 weeks of telemetry with a weekday profile and exponential smoothing. The P90
        line is the planning line: there is a one-in-ten chance of using more than that.
      </PageHead>
      <div className="grid lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] gap-5">
        <Section
          title={`${rows.length} tanks, most urgent first`}
          action={
            <div className="flex gap-2">
              <input aria-label="Search tanks" placeholder="Search" value={search} onChange={(e) => setSearch(e.target.value)} className="rounded-lg border border-line px-2.5 py-1.5 text-sm w-32" />
              <select aria-label="Product" value={product} onChange={(e) => setProduct(e.target.value as Product | 'all')} className="rounded-lg border border-line px-2 py-1.5 text-sm">
                <option value="all">All products</option>
                <option value="LIN">LIN</option>
                <option value="LOX">LOX</option>
                <option value="LAR">LAR</option>
              </select>
            </div>
          }
        >
          <div className="max-h-[640px] overflow-auto -mx-4">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-white text-xs text-ink-soft text-left">
                <tr className="[&_th]:font-medium [&_th]:px-3 [&_th]:py-2">
                  <th>Tank</th>
                  <th>Product</th>
                  <th>Level</th>
                  <th>Safety stock (P90)</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((t) => {
                  const u = urgency(t.runout_p90_days)
                  return (
                    <tr
                      key={t.id}
                      onClick={() => nav(`/tanks/${t.id}`)}
                      className={clsx('cursor-pointer border-t border-line hover:bg-frost [&_td]:px-3 [&_td]:py-2', sel?.id === t.id && 'bg-brand-soft')}
                    >
                      <td>
                        <button className="text-left" onClick={() => nav(`/tanks/${t.id}`)}>
                          <div className="font-medium">{t.id} {t.priority === 'critical' && <span className="chip bg-danger-soft text-danger ml-1">hospital</span>}</div>
                          <div className="text-xs text-ink-soft">{t.name}</div>
                        </button>
                      </td>
                      <td><span className="chip text-white" style={{ background: PRODUCT_COLOUR[t.product] }}>{t.product}</span></td>
                      <td className="w-32">
                        <div className="h-2 rounded bg-frost overflow-hidden">
                          <div className="h-full rounded" style={{ width: `${t.level_pct}%`, background: URGENCY_COLOUR[u] }} />
                        </div>
                        <div className="text-xs text-ink-soft mt-0.5">{t.level_pct}% · {tonnes(t.level_kg)}</div>
                      </td>
                      <td className="text-xs"><span className="font-medium" style={{ color: URGENCY_COLOUR[u] }}>{t.runout_p90}</span></td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </Section>
        {sel && <TankDetail tank={sel} weekday0={net.data?.weekday0 ?? 0} />}
      </div>
    </div>
  )
}

function TankDetail({ tank, weekday0 }: { tank: Tank; weekday0: number }) {
  const u = urgency(tank.runout_p90_days)
  const proj = tank.projection.map((p) => ({
    p50: Math.max(p.p50, 0),
    p90: Math.max(p.p90, 0),
    t: p.t,
    label: `${DAYS[(weekday0 + Math.floor(p.t)) % 7]} ${String(Math.round((p.t % 1) * 24)).padStart(2, '0')}:00`,
    band: [Math.max(p.p90, 0), Math.max(p.p10, 0)],
  }))
  const hist = tank.history.map((kg, i) => ({ day: i - tank.history.length, kg: Math.round(kg) }))
  return (
    <div className="space-y-5">
      <Section
        title={`${tank.id} · ${tank.name}`}
        subtitle={`${PRODUCT_NAME[tank.product]} · ${tonnes(tank.capacity_kg)} tank · access ${tank.access} · ${tank.max_vehicle === 'rigid' ? 'rigid tankers only' : 'any tanker'}`}
        action={<span className="chip" style={{ background: URGENCY_COLOUR[u] + '22', color: URGENCY_COLOUR[u] }}>{URGENCY_LABEL[u]}</span>}
      >
        <div className="grid grid-cols-4 gap-2 text-sm mb-3">
          <Fact k="Level now" v={`${tank.level_pct}%`} />
          <Fact k="Use per day" v={tonnes(tank.daily_use_kg)} />
          <Fact k="Safety stock" v={tonnes(tank.safety_kg)} />
          <Fact k="P90 reaches safety" v={tank.runout_p90} />
        </div>
        <p className="text-xs text-ink-soft mb-1">Projected level if no delivery is made.</p>
        <div className="h-72" data-testid="forecast-chart">
          <ResponsiveContainer>
            <ComposedChart data={proj} margin={{ left: 8, right: 8, top: 8 }}>
              <CartesianGrid stroke="#e7eef5" vertical={false} />
              <XAxis dataKey="label" interval={7} tick={{ fontSize: 11 }} />
              <YAxis domain={[0, tank.capacity_kg]} tickFormatter={(v) => `${(v / 1000).toFixed(0)} t`} tick={{ fontSize: 11 }} width={44} />
              <Tooltip formatter={(v) => (Array.isArray(v) ? `${num(Number(v[0]))}–${num(Number(v[1]))} kg` : `${num(Number(v))} kg`)} />
              <Area dataKey="band" name="P10–P90 band" stroke="none" fill="#1d6fa3" fillOpacity={0.15} />
              <Line dataKey="p50" name="Median forecast" stroke="#1d6fa3" strokeWidth={2} dot={false} />
              <Line dataKey="p90" name="P90 (planning)" stroke="#d43c2f" strokeDasharray="5 4" strokeWidth={1.5} dot={false} />
              <ReferenceLine y={tank.safety_kg} stroke="#f08c00" strokeDasharray="3 3" label={{ value: 'safety stock', fontSize: 11, fill: '#b36b00', position: 'insideBottomRight' }} />
              <ReferenceLine y={tank.fill_target_kg} stroke="#2f9e6b" strokeDasharray="3 3" label={{ value: 'fill to 90%', fontSize: 11, fill: '#1f8a5b', position: 'insideTopRight' }} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </Section>
      <Section title="Last 4 weeks of use" subtitle={`Backtest error over the last 14 days: model ${(tank.mape_model * 100).toFixed(1)}%, naive 7-day average ${(tank.mape_naive * 100).toFixed(1)}% (MAPE).`}>
        <div className="h-40">
          <ResponsiveContainer>
            <BarChart data={hist} margin={{ left: 8, right: 8 }}>
              <XAxis dataKey="day" tick={{ fontSize: 11 }} tickFormatter={(d) => `${d}d`} />
              <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `${(v / 1000).toFixed(1)}t`} width={40} />
              <Tooltip formatter={(v) => `${num(Number(v))} kg`} labelFormatter={(d) => `${-Number(d)} days ago`} />
              <Bar dataKey="kg" fill={PRODUCT_COLOUR[tank.product]} radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Section>
    </div>
  )
}

function Fact({ k, v }: { k: string; v: string }) {
  return (
    <div className="rounded-lg bg-frost px-2.5 py-2">
      <div className="label">{k}</div>
      <div className="font-medium mt-0.5">{v}</div>
    </div>
  )
}
