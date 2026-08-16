import { cn } from '@/lib/utils'
import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

interface KpiCardProps {
  icon?: LucideIcon
  label: string
  value: string | number
  hint?: ReactNode
  emphasis?: 'default' | 'warning' | 'destructive' | 'success'
  /** When set (0–100), renders a thin progress bar under the value, coloured by emphasis. */
  progress?: number
  /** Extra lines below the hint (e.g. surplus / deficit breakdown). */
  footer?: ReactNode
}

export function KpiCard({
  icon: Icon,
  label,
  value,
  hint,
  emphasis = 'default',
  progress,
  footer,
}: KpiCardProps) {
  const valueColor =
    emphasis === 'warning'
      ? 'text-status-issued'
      : emphasis === 'destructive'
        ? 'text-destructive'
        : emphasis === 'success'
          ? 'text-status-success'
          : 'text-foreground'

  const barColor =
    emphasis === 'warning'
      ? 'bg-status-issued'
      : emphasis === 'destructive'
        ? 'bg-destructive'
        : emphasis === 'success'
          ? 'bg-status-success'
          : 'bg-primary'

  return (
    <div className="rounded-md border border-border bg-card p-4 shadow-sm">
      <div className="mb-2 flex items-center gap-2 text-muted-foreground">
        {Icon && <Icon size={14} />}
        <span className="text-2xs font-semibold uppercase tracking-wide">{label}</span>
      </div>
      <div className={`font-mono text-3xl font-semibold tabular-nums leading-tight ${valueColor}`}>
        {value}
      </div>
      {progress != null && (
        <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-muted">
          <div
            className={cn('h-full rounded-full transition-[width] duration-500', barColor)}
            style={{ width: `${Math.min(100, Math.max(0, progress))}%` }}
          />
        </div>
      )}
      {hint && <div className="mt-1.5 text-xs text-muted-foreground">{hint}</div>}
      {footer && <div className="mt-1.5 space-y-0.5">{footer}</div>}
    </div>
  )
}
