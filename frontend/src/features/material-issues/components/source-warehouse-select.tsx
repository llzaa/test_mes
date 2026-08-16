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

interface SourceWarehouseSelectProps {
  value: number | null
  onChange: (next: number | null) => void
  disabled?: boolean
}

/**
 * Picker «Склад джерело» для MaterialIssueNote (T7).
 *
 * Після ADR-0006 склад — чиста локація без проекту, тож picker показує всі
 * активні склади. Власність матеріалу (`stock.project == WO.project`) перевіряє
 * backend на рівні рядків видачі, не вибір складу.
 */
export function SourceWarehouseSelect({ value, onChange, disabled }: SourceWarehouseSelectProps) {
  const { data: warehouses } = useSuspenseQuery(warehousesListQuery())
  const m = messages.materialIssues.fields
  const filtered = warehouses.filter((w) => w.is_active)
  return (
    <Select
      value={value != null ? String(value) : '__null__'}
      onValueChange={(v) => onChange(v === '__null__' ? null : Number(v))}
      disabled={disabled}
    >
      <SelectTrigger size="sm" className="w-full">
        <SelectValue placeholder={m.sourceWarehousePlaceholder} />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="__null__">
          <span className="text-xs italic text-text-muted">{m.sourceWarehousePlaceholder}</span>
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
