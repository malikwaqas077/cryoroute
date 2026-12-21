import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip } from 'react-leaflet'
import type { Route, Tank } from '../api/types'
import { routeColour, urgency, URGENCY_COLOUR } from '../lib/format'

interface Props {
  tanks: Tank[]
  depots: { id: string; name: string; lat: number; lon: number }[]
  routes?: Route[]
  highlight?: string | null
  onSelect?: (id: string) => void
  height?: number
}

/** Leaflet map of the estate. Route lines are drawn straight between stops; costing uses road distances. */
export function EstateMap({ tanks, depots, routes, highlight, onSelect, height = 460 }: Props) {
  const onRoute = new Set(routes?.flatMap((r) => r.stops.map((s) => s.customer_id)) ?? [])
  return (
    <div style={{ height }} className="rounded-xl overflow-hidden border border-line" data-testid="estate-map">
      <MapContainer center={[53.5, -2.25]} zoom={8} scrollWheelZoom={false} style={{ height: '100%', width: '100%' }}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          className="grayscale-[60%] opacity-80"
        />
        {routes?.map((r, i) => (
          <Polyline
            key={r.tanker_id}
            positions={[[r.depot_lat, r.depot_lon], ...r.stops.map((s) => [s.lat, s.lon] as [number, number]), [r.depot_lat, r.depot_lon]]}
            pathOptions={{ color: routeColour(i), weight: 3, opacity: 0.85 }}
          >
            <Tooltip sticky>
              {r.tanker_id}: {r.stops.length} drops, {r.km} km
            </Tooltip>
          </Polyline>
        ))}
        {tanks.map((t) => {
          const u = urgency(t.runout_p90_days)
          const dim = routes && !onRoute.has(t.id)
          return (
            <CircleMarker
              key={t.id}
              center={[t.lat, t.lon]}
              radius={t.id === highlight ? 10 : t.priority === 'critical' ? 7 : 5.5}
              pathOptions={{ color: t.id === highlight ? '#10223a' : '#ffffff', weight: t.id === highlight ? 3 : 1.5, fillColor: URGENCY_COLOUR[u], fillOpacity: dim ? 0.35 : 0.95 }}
              eventHandlers={{ click: () => onSelect?.(t.id) }}
            >
              <Tooltip>
                <b>{t.id}</b> {t.name}
                <br />
                {t.product} · {t.level_pct}% full · safety stock (P90) {t.runout_p90}
              </Tooltip>
            </CircleMarker>
          )
        })}
        {depots.map((d) => (
          <CircleMarker key={d.id} center={[d.lat, d.lon]} radius={9} pathOptions={{ color: '#0b2545', weight: 3, fillColor: '#ffb547', fillOpacity: 1 }}>
            <Tooltip permanent direction="top" offset={[0, -8]}>
              Depot {d.id}
            </Tooltip>
          </CircleMarker>
        ))}
      </MapContainer>
    </div>
  )
}

export function UrgencyLegend() {
  const items: [string, string][] = [
    [URGENCY_COLOUR.critical, '< 1 day to safety stock'],
    [URGENCY_COLOUR.soon, '< 2.5 days'],
    [URGENCY_COLOUR.watch, '< 5 days'],
    [URGENCY_COLOUR.ok, 'comfortable'],
    ['#ffb547', 'depot'],
  ]
  return (
    <div className="flex flex-wrap gap-3 text-xs text-ink-soft">
      {items.map(([c, l]) => (
        <span key={l} className="flex items-center gap-1.5">
          <span className="h-3 w-3 rounded-full border border-white shadow" style={{ background: c }} />
          {l}
        </span>
      ))}
      <span>P90 forecast. Large dots are hospitals (medical oxygen).</span>
    </div>
  )
}
