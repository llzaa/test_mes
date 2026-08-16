import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import type { WarehouseTotal } from '../types'

interface Props {
  totals: WarehouseTotal[]
  selected: number[]
  onChange: (next: number[]) => void
}

export function WarehouseStrip({ totals, selected, onChange }: Props) {
  const isAllActive = selected.length === 0

  const toggle = (id: number | null) => {
    if (id === null) return onChange([])
    if (selected.includes(id)) return onChange(selected.filter((x) => x !== id))
    return onChange([...selected, id])
  }

  return (
    <div className="flex flex-wrap gap-2">
      {totals.map((t) => {
        const isActive = t.warehouse_id === null ? isAllActive : selected.includes(t.warehouse_id)
        return (
          <button
            key={t.warehouse_id ?? 'all'}
            type="button"
            onClick={() => toggle(t.warehouse_id)}
            className={cn(
              'flex items-center gap-2 rounded-full border px-3 py-1 text-xs transition-colors',
              isActive
                ? 'border-primary bg-primary/10 text-primary'
                : 'border-border bg-card text-muted-foreground hover:bg-secondary/60',
            )}
          >
            <span className="font-mono">{t.warehouse_code === 'ALL' ? 'Усі' : t.warehouse_code}</span>
            <Badge variant="secondary" className="font-mono tabular-nums">
              {t.quantity}
            </Badge>
          </button>
        )
      })}
    </div>
  )
}
