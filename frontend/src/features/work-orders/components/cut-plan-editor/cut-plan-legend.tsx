import { cn } from '@/lib/utils'
import type { CSSProperties } from 'react'

interface Item {
  label: string
  bgClass?: string
  style?: CSSProperties
}

const ITEMS: Item[] = [
  { label: 'placement · клік для редагування', bgClass: 'bg-primary' },
  {
    label: 'залишок · клік щоб додати',
    style: {
      backgroundImage:
        'repeating-linear-gradient(45deg, rgba(234,179,8,0.18) 0 3px, rgba(234,179,8,0.55) 3px 6px)',
    },
  },
  {
    label: 'до зварного',
    style: {
      backgroundImage:
        'repeating-linear-gradient(135deg, rgba(59,130,246,0.20) 0 3px, rgba(59,130,246,0.55) 3px 6px)',
    },
  },
  { label: 'відхід', bgClass: 'bg-muted' },
]

export function CutPlanLegend({ showJoined }: { showJoined?: boolean }) {
  const items = showJoined ? ITEMS : ITEMS.filter((_, i) => i !== 2)
  return (
    <div className="mt-2.5 flex flex-wrap gap-3.5 font-mono text-[11px] text-muted-foreground">
      {items.map((it) => (
        <span key={it.label} className="inline-flex items-center gap-1.5">
          <span
            className={cn('inline-block size-3 rounded-sm border border-border', it.bgClass)}
            style={it.style}
            aria-hidden
          />
          {it.label}
        </span>
      ))}
    </div>
  )
}
