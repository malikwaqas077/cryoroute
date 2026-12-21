import type { Route } from '../api/types'
import { mins, routeColour } from '../lib/format'

const START = 6 * 60
const END = 19 * 60

/** Tanker day as a timeline: unload blocks over a 06:00–19:00 shift. */
export function Gantt({ routes }: { routes: Route[] }) {
  const x = (m: number) => `${((Math.min(Math.max(m, START), END + 60) - START) / (END - START)) * 100}%`
  return (
    <div className="space-y-1.5" data-testid="gantt">
      <div className="relative h-4 ml-24 text-[10px] text-ink-soft">
        {[6, 8, 10, 12, 14, 16, 18].map((h) => (
          <span key={h} className="absolute -translate-x-1/2" style={{ left: x(h * 60) }}>{String(h).padStart(2, '0')}:00</span>
        ))}
      </div>
      {routes.map((r, i) => (
        <div key={r.tanker_id} className="flex items-center gap-2">
          <div className="w-22 shrink-0 text-xs font-medium truncate" title={r.tanker_id}>{r.tanker_id}</div>
          <div className="relative h-6 flex-1 rounded bg-frost">
            <div className="absolute inset-y-[11px] h-0.5 rounded" style={{ left: x(START), width: `calc(${x(mins(r.end))} - 0%)`, background: routeColour(i), opacity: 0.35 }} />
            {r.stops.map((s) => (
              <div
                key={s.customer_id}
                title={`${s.customer_id} ${s.start}–${s.depart}, ${s.qty_kg.toLocaleString()} kg`}
                className="absolute top-0.5 bottom-0.5 rounded-sm text-[9px] text-white flex items-center justify-center overflow-hidden"
                style={{ left: x(mins(s.start)), width: `calc(${x(mins(s.depart))} - ${x(mins(s.start))})`, background: routeColour(i), minWidth: 6 }}
              >
                {s.customer_id}
              </div>
            ))}
            <div className="absolute top-0 bottom-0 w-px bg-ink/50" style={{ left: x(mins(r.end)) }} title={`back at depot ${r.end}`} />
          </div>
        </div>
      ))}
    </div>
  )
}
