import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { WO_STATUSES, type WoStatus } from '../types'

interface FilterBarProps {
  status: WoStatus | undefined
  onChange: (next: { status?: WoStatus }) => void
}

/**
 * URL-driven filter bar — single horizontal segmented group (Статус)
 * matching the MES handoff WorkOrdersList layout. "Всі" — canonical "no filter".
 *
 * Тип-фільтр прибраний: лишається тільки cutter, фільтр не має сенсу.
 */
export function FilterBar({ status, onChange }: FilterBarProps) {
  return (
    <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2">
      <ToggleGroup
        label={messages.workOrders.filters.status}
        value={status}
        onChange={(v) => onChange({ status: v })}
        options={[
          { value: undefined, label: messages.workOrders.filters.all },
          ...WO_STATUSES.map((s) => ({ value: s, label: messages.status[s] })),
        ]}
      />
    </div>
  )
}

interface ToggleGroupOption<V> {
  value: V
  label: string
}

interface ToggleGroupProps<V> {
  label: string
  value: V
  onChange: (next: V) => void
  options: readonly ToggleGroupOption<V>[]
}

function ToggleGroup<V>({ label, value, onChange, options }: ToggleGroupProps<V>) {
  return (
    <div className="flex items-center gap-2">
      <span className="font-mono text-2xs font-semibold uppercase tracking-[0.1em] text-muted-foreground">
        {label}
      </span>
      <div className="inline-flex overflow-hidden rounded border border-border-light">
        {options.map((opt, i) => {
          const active = opt.value === value
          return (
            <button
              key={String(opt.value ?? '__all__')}
              type="button"
              onClick={() => onChange(opt.value)}
              aria-pressed={active}
              className={cn(
                'border-r border-border-light px-3 py-1 text-xs font-medium last:border-r-0 transition-colors',
                'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                active
                  ? 'bg-accent text-accent-fg font-semibold shadow-[0_0_8px_rgba(174,234,0,0.4)]'
                  : 'bg-card text-muted-foreground hover:text-foreground hover:bg-secondary',
              )}
              data-toggle-group-value={String(opt.value ?? '')}
              {...(i === 0 ? { 'data-first': '' } : {})}
            >
              {opt.label}
            </button>
          )
        })}
      </div>
    </div>
  )
}
