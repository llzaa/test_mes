import { formatInteger } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useMemo } from 'react'
import type { EditableLot, JoinedPart } from '../../types/cut-plan-edit'
import {
  applyJoinsToLot,
  borrowedOf,
  placementsOf,
  remnantOf,
  scrapOf,
} from '../../utils/cut-plan-math'

interface Props {
  lots: readonly EditableLot[]
  joinedParts: readonly JoinedPart[]
}

export function EfficiencyStrip({ lots, joinedParts }: Props) {
  const stats = useMemo(() => {
    let totalLen = 0
    let used = 0
    let kerfTotal = 0
    let remnant = 0
    let scrap = 0
    let borrowed = 0
    let placementsCount = 0
    for (const lot of lots) {
      const view = applyJoinsToLot(lot, joinedParts)
      const pls = placementsOf(view)
      totalLen += lot.sourceLengthMm
      placementsCount += pls.length
      used += pls.reduce((s, p) => s + p.size, 0)
      kerfTotal += pls.length * (lot.kerfMm || 0)
      remnant += remnantOf(view)
      scrap += scrapOf(view)
      borrowed += borrowedOf(view).reduce((s, b) => s + b.size, 0)
    }
    const utilization = totalLen ? Math.round(((used + borrowed) / totalLen) * 100) : 0
    return { totalLen, used, kerfTotal, remnant, scrap, borrowed, utilization, placementsCount }
  }, [lots, joinedParts])

  if (lots.length === 0) return null

  const toneClass =
    stats.utilization >= 80 ? 'text-primary' : stats.utilization >= 60 ? '' : 'text-warning'

  return (
    <div className="flex items-center gap-6 rounded-md border border-primary/40 bg-gradient-to-r from-primary/10 to-secondary/20 px-3.5 py-2.5">
      <Stat label="Утилізація" value={`${stats.utilization}%`} toneClass={toneClass} />
      <div className="min-w-30 max-w-80 flex-1">
        <div className="relative h-1.5 overflow-hidden rounded-full border border-border bg-secondary/40">
          <div
            className="absolute left-0 top-0 bottom-0 bg-primary shadow-[0_0_8px_var(--primary)] transition-[width]"
            style={{ width: `${stats.utilization}%` }}
          />
        </div>
      </div>
      <Stat
        label="Деталі"
        value={formatInteger(stats.used + stats.borrowed)}
        suffix="мм"
        toneClass="text-primary"
      />
      {stats.borrowed > 0 && (
        <Stat
          label="Зварні"
          value={formatInteger(stats.borrowed)}
          suffix="мм"
          toneClass="text-info"
        />
      )}
      <Stat
        label="Залишки"
        value={formatInteger(stats.remnant)}
        suffix="мм"
        toneClass="text-warning"
      />
      <Stat
        label="Скрап + керф"
        value={formatInteger(stats.scrap + stats.kerfTotal)}
        suffix="мм"
        toneClass="text-muted-foreground"
      />
      <Stat
        label="Total"
        value={formatInteger(stats.totalLen)}
        suffix="мм"
        toneClass="text-muted-foreground"
      />
    </div>
  )
}

function Stat({
  label,
  value,
  suffix,
  toneClass,
}: {
  label: string
  value: string
  suffix?: string
  toneClass?: string
}) {
  return (
    <div className="flex flex-col gap-px">
      <span className="text-[9.5px] font-semibold uppercase tracking-wider text-muted-foreground">
        {label}
      </span>
      <span className={cn('font-mono text-[13px] font-bold tabular-nums', toneClass)}>
        {value}
        {suffix && (
          <span className="ml-0.5 text-[10px] font-medium text-muted-foreground">{suffix}</span>
        )}
      </span>
    </div>
  )
}
