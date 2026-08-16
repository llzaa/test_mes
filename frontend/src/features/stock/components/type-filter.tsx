import { cn } from '@/lib/utils'
import { messages } from '@/lib/i18n/messages'
import type { StockItemType, StockTypeTotal } from '../types'

const TYPES: StockItemType[] = ['material', 'remnant', 'part', 'assembly']

interface Props {
  selected: StockItemType[]
  onChange: (next: StockItemType[]) => void
  totals?: StockTypeTotal[]
}

export function TypeFilter({ selected, onChange, totals }: Props) {
  const toggle = (t: StockItemType) => {
    if (selected.includes(t)) return onChange(selected.filter((x) => x !== t))
    return onChange([...selected, t])
  }

  const countFor = (t: StockItemType): number | undefined =>
    totals?.find((x) => x.item_type === t)?.quantity

  return (
    <div className="flex flex-wrap gap-2">
      {TYPES.map((t) => {
        const isActive = selected.includes(t)
        const count = countFor(t)
        return (
          <button
            key={t}
            type="button"
            onClick={() => toggle(t)}
            className={cn(
              'inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs transition-colors',
              isActive
                ? 'border-primary bg-primary/10 text-primary'
                : 'border-border bg-card text-muted-foreground hover:bg-secondary/60',
            )}
          >
            <span>{messages.stock.types[t]}</span>
            {count != null && (
              <span className="font-mono tabular-nums opacity-80">{count}</span>
            )}
          </button>
        )
      })}
    </div>
  )
}
