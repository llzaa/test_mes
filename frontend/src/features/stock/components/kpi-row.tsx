import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import type { StockSummary } from '../types'

interface Props {
  summary: StockSummary
}

interface CardSpec {
  label: string
  value: string
  hint?: string
}

export function KpiRow({ summary }: Props) {
  const cards: CardSpec[] = [
    {
      label: messages.stock.kpi.totalQuantity,
      value: formatInteger(summary.total_quantity),
      hint: messages.stock.expand.unit,
    },
    {
      label: messages.stock.kpi.totalGroups,
      value: formatInteger(summary.total_groups),
    },
    {
      label: messages.stock.kpi.biggestWarehouse,
      value: summary.biggest_warehouse?.warehouse_code ?? '—',
      hint:
        summary.biggest_warehouse != null
          ? `${formatInteger(summary.biggest_warehouse.quantity)} ${messages.stock.expand.unit}`
          : undefined,
    },
    {
      label: messages.stock.kpi.uniqueCodes,
      value: formatInteger(summary.unique_codes),
    },
  ]

  return (
    <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
      {cards.map((c) => (
        <div
          key={c.label}
          className="rounded-md border border-border bg-card px-4 py-3"
        >
          <div className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">
            {c.label}
          </div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="font-mono text-xl font-semibold tabular-nums text-foreground">
              {c.value}
            </span>
            {c.hint && (
              <span className="text-xs text-muted-foreground tabular-nums">{c.hint}</span>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}
