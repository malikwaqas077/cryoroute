import { Activity, Boxes, FlaskConical, Gauge, Route as RouteIcon } from 'lucide-react'
import { NavLink, Outlet } from 'react-router-dom'
import clsx from 'clsx'

const NAV = [
  { to: '/', label: 'Overview', icon: Gauge },
  { to: '/tanks', label: 'Tanks & forecasts', icon: Boxes },
  { to: '/plan', label: 'Delivery plan', icon: RouteIcon },
  { to: '/twin', label: 'Digital twin', icon: Activity },
  { to: '/method', label: 'Method & evidence', icon: FlaskConical },
]

export function Logo() {
  return (
    <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden>
      <rect width="32" height="32" rx="7" fill="#13315c" />
      <path d="M16 5v22M6.5 10.5l19 11M25.5 10.5l-19 11" stroke="#7fd3ff" strokeWidth="2.6" strokeLinecap="round" />
      <circle cx="16" cy="16" r="3.2" fill="#ffb547" />
    </svg>
  )
}

export function Layout() {
  return (
    <div className="min-h-full flex flex-col">
      <header className="bg-night text-white">
        <div className="mx-auto max-w-[1440px] px-5 flex items-center gap-6 h-16">
          <div className="flex items-center gap-2.5">
            <Logo />
            <div>
              <div className="font-display font-semibold text-lg leading-none">CryoRoute</div>
              <div className="text-[11px] text-ice/80 leading-tight mt-0.5">Bulk gas inventory routing · decision support</div>
            </div>
          </div>
          <nav className="flex gap-1 ml-4 overflow-x-auto" aria-label="Main">
            {NAV.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) =>
                  clsx(
                    'flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm whitespace-nowrap transition-colors',
                    isActive ? 'bg-white/15 text-white' : 'text-white/75 hover:text-white hover:bg-white/10',
                  )
                }
              >
                <Icon size={15} aria-hidden /> {label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto hidden lg:block text-[11px] text-white/70 text-right leading-tight">
            Self-initiated demo for the Manchester × BOC KTP application
            <br />
            Synthetic customers and telemetry · real road distances
          </div>
        </div>
      </header>
      <main className="flex-1 mx-auto w-full max-w-[1440px] px-5 py-6">
        <Outlet />
      </main>
      <footer className="border-t border-line text-xs text-ink-soft">
        <div className="mx-auto max-w-[1440px] px-5 py-3 flex flex-wrap gap-x-4 gap-y-1">
          <span>CryoRoute v0.1.0 by Waqas Ahmad. Not affiliated with or endorsed by BOC or Linde.</span>
          <span>All sites, tanks and consumption are invented. Road distances © OpenStreetMap contributors (OSRM).</span>
          <a className="underline" href="https://github.com/malikwaqas077/cryoroute">Source on GitHub</a>
          <a className="underline" href="api/docs">API docs</a>
        </div>
      </footer>
    </div>
  )
}
