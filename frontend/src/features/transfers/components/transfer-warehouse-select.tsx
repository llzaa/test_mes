import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { warehousesListQuery } from '@/features/references/warehouses/queries/warehouse-query'
import { useSuspenseQuery } from '@tanstack/react-query'

interface TransferWarehouseSelectProps {
  value: number | null
  onChange: (next: number | null) => void
  /**
   * The warehouse chosen on the *other* field (source↔destination pair). After
   * ADR-0006 same-warehouse is a valid move (project-only re-stamp), so it is
   * **not** filtered out — only marked with a soft «· той самий» hint.
   */
  excludeId?: number | null
  placeholder: string
  disabled?: boolean
  id?: string
}

/**
 * Warehouse picker для Transfer документа.
 *
 * Після ADR-0006 склад — чиста локація без проекту; picker показує всі активні
 * склади. Transfer дозволяє той самий склад джерела й призначення (перештамп
 * проекту без фізичного руху) — заборонений лише повний no-op, що ловить
 * backend на post.
 */
export function TransferWarehouseSelect({
  value,
  onChange,
  excludeId,
  placeholder,
  disabled,
  id,
}: TransferWarehouseSelectProps) {
  const { data: warehouses } = useSuspenseQuery(warehousesListQuery())
  const filtered = warehouses.filter((w) => w.is_active)
  return (
    <Select
      value={value != null ? String(value) : ''}
      onValueChange={(v) => onChange(v ? Number(v) : null)}
      disabled={disabled}
    >
      <SelectTrigger id={id} size="sm" className="w-full">
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        {filtered.map((w) => (
          <SelectItem key={w.id} value={String(w.id)}>
            <span className="inline-flex items-baseline gap-2">
              <span className="font-mono text-xs font-semibold text-accent">{w.code}</span>
              <span className="text-xs text-text-secondary">{w.name}</span>
              {excludeId != null && w.id === excludeId && (
                <span className="text-xs italic text-text-muted">· той самий</span>
              )}
            </span>
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
