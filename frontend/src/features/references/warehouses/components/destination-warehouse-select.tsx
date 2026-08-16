import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { warehousesListQuery } from '@/features/references/warehouses/queries/warehouse-query'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'

interface DestinationWarehouseSelectProps {
  value: number | null
  onChange: (next: number | null) => void
  disabled?: boolean
}

/**
 * Picker «Склад призначення» — shared component для документів які мають
 * `destination_warehouse` FK (StockReceipt T6, GoodsReceipt T8).
 *
 * Після ADR-0006 склад — чиста локація без проекту, тож picker показує всі
 * активні склади.
 */
export function DestinationWarehouseSelect({
  value,
  onChange,
  disabled,
}: DestinationWarehouseSelectProps) {
  const { data: warehouses } = useSuspenseQuery(warehousesListQuery())
  const m = messages.stockReceipts.fields
  const filtered = warehouses.filter((w) => w.is_active)
  return (
    <Select
      value={value != null ? String(value) : '__null__'}
      onValueChange={(v) => onChange(v === '__null__' ? null : Number(v))}
      disabled={disabled}
    >
      <SelectTrigger size="sm" className="w-full">
        <SelectValue placeholder={m.destinationWarehousePlaceholder} />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="__null__">
          <span className="text-xs italic text-text-muted">
            {m.destinationWarehousePlaceholder}
          </span>
        </SelectItem>
        {filtered.map((w) => (
          <SelectItem key={w.id} value={String(w.id)}>
            <span className="inline-flex items-baseline gap-2">
              <span className="font-mono text-xs font-semibold text-accent">{w.code}</span>
              <span className="text-xs text-text-secondary">{w.name}</span>
            </span>
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
