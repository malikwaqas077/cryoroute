import { useQuery } from '@tanstack/react-query'
import { Bar, BarChart, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api/client'
import { PageHead, Section, Spinner } from '../components/ui'
import { usePlan } from '../lib/planStore'

const PIPE = [
  ['Telemetry', 'Daily tank use, 8 weeks per tank'],
  ['Forecast', 'Weekday profile × smoothed level; P10/P50/P90 from each tank’s own errors'],
  ['Candidates', 'Who must get a drop by which day (P90 to safety stock), who may take an early drop'],
  ['ALNS', '5 destroy × 2 repair heuristics, adaptive selection, simulated annealing'],
  ['Explain + overrule', 'A reason for every stop and every omission; planner locks are hard constraints'],
  ['Digital twin', '28-day stochastic test against a re-order-point policy'],
]

export function Method() {
  const b = useQuery({ queryKey: ['bench'], queryFn: api.benchmarks })
  const net = useQuery({ queryKey: ['network'], queryFn: api.network })
  const { plan } = usePlan()
  const st = plan?.stats

  return (
    <div className="space-y-5">
      <PageHead title="Method and evidence">
        How the plan is made, how good it is, and what is not real yet. Numbers on this page are produced by
        <code className="mx-1 text-xs bg-frost px-1 rounded">scripts/benchmark.py</code>in the repository.
      </PageHead>

      <Section title="Pipeline">
        <ol className="grid md:grid-cols-6 gap-2">
          {PIPE.map(([h, t], i) => (
            <li key={h} className="rounded-lg bg-frost p-3 relative">
              <div className="label">Step {i + 1}</div>
              <div className="font-semibold text-sm mt-0.5">{h}</div>
              <div className="text-xs text-ink-soft mt-1">{t}</div>
            </li>
          ))}
        </ol>
      </Section>

      <div className="grid lg:grid-cols-2 gap-5">
        <Section title="Exact check: ALNS vs a proven optimum" subtitle="Single-day capacitated routing sub-problems (9–12 sites, up to 3 tankers) solved to optimality with HiGHS (MILP, MTZ). Same objective for both.">
          {!b.data?.milp_gap ? <Spinner /> : (
            <>
              <div className="grid grid-cols-3 gap-2 mb-3 text-center">
                <Box k="Mean gap" v={`${b.data.milp_gap.mean_gap_pct.toFixed(2)}%`} />
                <Box k="Worst gap" v={`${b.data.milp_gap.max_gap_pct.toFixed(2)}%`} />
                <Box k="Optimum matched" v={`${b.data.milp_gap.optimal_found} / ${b.data.milp_gap.rows.length}`} />
              </div>
              <table className="w-full text-xs">
                <thead className="text-ink-soft text-left"><tr><th className="font-medium">#</th><th className="font-medium">Sites</th><th className="font-medium">MILP £</th><th className="font-medium">ALNS £</th><th className="font-medium">Gap</th><th className="font-medium">MILP s</th><th className="font-medium">ALNS s</th></tr></thead>
                <tbody className="[&_tr]:border-t [&_tr]:border-line [&_td]:py-1">
                  {b.data.milp_gap.rows.map((r) => (
                    <tr key={r.instance}><td>{r.instance + 1}</td><td>{r.stops} {r.product}</td><td>{r.milp_obj.toFixed(0)}</td><td>{r.alns_obj.toFixed(0)}</td><td>{r.gap_pct.toFixed(2)}%</td><td>{r.milp_s}{r.proven === false && <span title="hit the time limit: best found, not proven optimal"> (limit)</span>}</td><td>{r.alns_s}</td></tr>
                  ))}
                </tbody>
              </table>
              <p className="text-xs text-ink-soft mt-2">{b.data.milp_gap.proven !== undefined && `${b.data.milp_gap.proven} of ${b.data.milp_gap.rows.length} solved to proven optimality within ${b.data.milp_gap.time_limit_s} s; for the rest the gap is against HiGHS's best solution at the limit. `}The MILP's run time grows fast with size; the full 3-day problem (about 50 candidate sites, 10 tankers, reloads, breaks) is where the heuristic earns its place.</p>
            </>
          )}
        </Section>

        <Section title="Does the adaptive selection help?" subtitle="Hyper-heuristic ablation: final cost over 6 seeds on today's 3-day instance, adaptive roulette vs uniform random choice of heuristics (500 iterations).">
          {!b.data?.operator_ablation ? <Spinner /> : (
            <div className="grid grid-cols-2 gap-2 text-center">
              <Box k="Adaptive (mean ± sd)" v={`£${b.data.operator_ablation.adaptive.mean.toFixed(0)} ± ${b.data.operator_ablation.adaptive.sd.toFixed(0)}`} />
              <Box k="Uniform (mean ± sd)" v={`£${b.data.operator_ablation.uniform.mean.toFixed(0)} ± ${b.data.operator_ablation.uniform.sd.toFixed(0)}`} />
              <p className="col-span-2 text-xs text-ink-soft text-left">
                {Math.abs(b.data.operator_ablation.adaptive.mean - b.data.operator_ablation.uniform.mean) <
                b.data.operator_ablation.adaptive.sd + b.data.operator_ablation.uniform.sd
                  ? 'No measurable difference at this size: both settle on the same few solutions. Adaptive selection usually pays off on larger, longer searches; testing that on real BOC volumes is a research question for the KTP.'
                  : 'The difference is larger than the seed-to-seed spread.'}
              </p>
            </div>
          )}
          {st ? (
            <div className="mt-4 grid grid-cols-2 gap-4">
              <div>
                <div className="label mb-1">Learned destroy weights (last plan)</div>
                <div className="h-40">
                  <ResponsiveContainer>
                    <BarChart data={Object.entries(st.weights_destroy).map(([k, v]) => ({ k, v }))} layout="vertical" margin={{ left: 10 }}>
                      <XAxis type="number" hide />
                      <YAxis type="category" dataKey="k" tick={{ fontSize: 11 }} width={56} />
                      <Tooltip />
                      <Bar dataKey="v" fill="#1d6fa3" radius={[0, 3, 3, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
              <div>
                <div className="label mb-1">Best cost by iteration (last plan)</div>
                <div className="h-40">
                  <ResponsiveContainer>
                    <LineChart data={st.history.map((v, i) => ({ it: i * 10, v }))}>
                      <XAxis dataKey="it" tick={{ fontSize: 10 }} />
                      <YAxis domain={['auto', 'auto']} tick={{ fontSize: 10 }} width={44} />
                      <Tooltip />
                      <Line dataKey="v" stroke="#d43c2f" dot={false} strokeWidth={2} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
                <div className="text-xs text-ink-soft">{st.iterations} iterations in {st.seconds}s · £{st.initial_cost.toFixed(0)} → £{st.best_cost.toFixed(0)} (objective incl. delivery credit)</div>
              </div>
            </div>
          ) : <p className="text-xs text-ink-soft mt-3">Run a plan to see the learned operator weights and convergence.</p>}
        </Section>
      </div>

      <div className="grid lg:grid-cols-2 gap-5">
        <Section title="Model and rules">
          <ul className="text-sm space-y-1.5 list-disc pl-5">
            <li><b>Problem:</b> multi-period inventory routing with a vendor-managed estate: decide visit day, tanker, sequence and quantity (fill to 90%).</li>
            <li><b>Hard rules:</b> product/tanker match, rigid-only sites, delivery access windows, 13 h shift, 9 h driving, 45 min break after 4 h 30 driving, depot reloads when a drop will not fit, tankers off the road.</li>
            <li><b>Safety:</b> a tank must be visited before its P90 forecast reaches safety stock; arriving with P90 below safety is penalised, hospitals ×3.</li>
            <li><b>Objective:</b> km cost + driver time + tanker-day cost − credit per tonne delivered (favours full drops), plus risk penalties.</li>
            <li><b>Baseline:</b> re-order point (safety + 1 day's use), most urgent first, nearest compatible site, one day at a time.</li>
            <li><b>Roads:</b> {net.data?.matrix_source ?? '…'}.</li>
          </ul>
        </Section>
        <Section title="Honest limits and what a KTP would add">
          <ul className="text-sm space-y-1.5 list-disc pl-5">
            <li>All customers, tanks, consumption and costs are invented; towns and road distances are real. Nothing here uses BOC data.</li>
            <li>One tank per site and one product per tanker; real fleets have multi-compartment vehicles, several tanks per site and production limits at the plants.</li>
            <li>Driver-hours rules are simplified (one break rule, no weekly limits or split breaks).</li>
            <li>Forecasts ignore holidays, weather and customer production plans; a KTP would add these and learn from planners' overrides.</li>
            <li>Next steps: validate on historical BOC plans, compare with the current planning tool, add hyper-heuristic operator learning across days, and co-design the screens with planners.</li>
          </ul>
        </Section>
      </div>
    </div>
  )
}

function Box({ k, v }: { k: string; v: string }) {
  return (
    <div className="rounded-lg bg-frost px-2 py-2">
      <div className="label">{k}</div>
      <div className="font-display text-lg font-semibold">{v}</div>
    </div>
  )
}
