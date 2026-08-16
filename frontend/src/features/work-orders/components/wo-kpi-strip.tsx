import { cn } from '@/lib/utils'
import type { ReactNode } from 'react'

/**
 * KPI strip rendered between WO header card and the section list — bundle parity.
 *
 * One row of equal-width pillars; each pillar shows a small uppercase
 * label, a big monospace value (tabular-nums for stable column widths),
 * and an optional muted sub-line. Tone modulates the value color.
 *
 * Variants are passed in by the page-level orchestrator (cutter vs
 * welder/fitter) so this primitive stays unaware of WO domain shape.
 */
export interface WoKpiItem {
  label: string
  value: ReactNode
  sub?: ReactNode
  tone?: 'default' | 'positive' | 'warning' | 'negative'
}

const TONE_CLASS: Record<NonNullable<WoKpiItem['tone']>, string> = {
  default: 'text-foreground',
  positive: 'text-status-posted',
  warning: 'text-status-issued',
  negative: 'text-destructive',
}

export function WoKpiStrip({ items }: { items: readonly WoKpiItem[] }) {
  if (items.length === 0) return null
  return (
    <div
      data-slot="wo-kpi-strip"
      className="flex divide-x divide-border rounded-md border border-border bg-card"
    >
      {items.map((k) => (
        <div key={k.label} className="flex flex-1 flex-col gap-1 px-4 py-2.5">
          <div className="text-2xs font-semibold uppercase tracking-[0.04em] text-muted-foreground">
            {k.label}
          </div>
          <div
            className={cn(
              'font-mono text-2xl font-semibold leading-none tabular-nums',
              TONE_CLASS[k.tone ?? 'default'],
            )}
          >
            {k.value}
          </div>
          {k.sub != null && <div className="font-mono text-2xs text-muted-foreground">{k.sub}</div>}
        </div>
      ))}
    </div>
  )
}
