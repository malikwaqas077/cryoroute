import clsx from 'clsx'
import type { ReactNode } from 'react'

export function Stat({ label, value, sub, tone }: { label: string; value: ReactNode; sub?: ReactNode; tone?: 'good' | 'bad' | 'warn' }) {
  return (
    <div className="card px-4 py-3">
      <div className="label">{label}</div>
      <div className="font-display text-2xl font-semibold mt-1">{value}</div>
      {sub && (
        <div className={clsx('text-xs mt-0.5', tone === 'good' && 'text-good', tone === 'bad' && 'text-danger', tone === 'warn' && 'text-warn-ink', !tone && 'text-ink-soft')}>
          {sub}
        </div>
      )}
    </div>
  )
}

export function Section({ title, subtitle, action, children, className }: { title: string; subtitle?: ReactNode; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={clsx('card p-4', className)}>
      <div className="flex items-start gap-3 mb-3">
        <div>
          <h2 className="font-semibold text-base">{title}</h2>
          {subtitle && <p className="text-xs text-ink-soft mt-0.5">{subtitle}</p>}
        </div>
        {action && <div className="ml-auto">{action}</div>}
      </div>
      {children}
    </section>
  )
}

export function PageHead({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end gap-4 mb-5">
      <div className="max-w-3xl">
        <h1 className="text-2xl font-semibold">{title}</h1>
        {children && <p className="text-sm text-ink-soft mt-1">{children}</p>}
      </div>
      {action && <div className="ml-auto">{action}</div>}
    </div>
  )
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 text-sm text-ink-soft">
      <span className="h-4 w-4 rounded-full border-2 border-brand border-t-transparent animate-spin" />
      {label ?? 'Loading…'}
    </div>
  )
}

export function ErrorBox({ error }: { error: unknown }) {
  return <div role="alert" className="rounded-lg bg-danger-soft text-danger text-sm px-3 py-2">{String((error as Error)?.message ?? error)}</div>
}

export function Delta({ a, b, lowerIsBetter = true, unit = '%' }: { a: number; b: number; lowerIsBetter?: boolean; unit?: string }) {
  if (!a) return null
  const pct = ((b - a) / a) * 100
  const good = lowerIsBetter ? pct < 0 : pct > 0
  return (
    <span className={clsx('chip', Math.abs(pct) < 0.5 ? 'bg-frost text-ink-soft' : good ? 'bg-good-soft text-good' : 'bg-danger-soft text-danger')}>
      {pct > 0 ? '+' : ''}
      {pct.toFixed(1)}
      {unit}
    </span>
  )
}
