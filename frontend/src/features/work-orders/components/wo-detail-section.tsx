import { cn } from '@/lib/utils'
import { ChevronDown, ChevronRight } from 'lucide-react'
import { type ReactNode, useState } from 'react'

/**
 * Section card used by the WO detail orchestrators (and now KPI strip + status rail).
 *
 * Layout mirrors the bundle: bordered card with a slim header strip
 * (chevron · icon · title · hint · right-aligned action slot). Optional
 * `collapsible` lets sections start collapsed for read-only states
 * where the body is rarely consulted (e.g. header card on a posted WO).
 */
interface WoDetailSectionProps {
  title: string
  hint?: string
  icon?: ReactNode
  right?: ReactNode
  collapsible?: boolean
  defaultCollapsed?: boolean
  children: ReactNode
  className?: string
}

export function WoDetailSection({
  title,
  hint,
  icon,
  right,
  collapsible = false,
  defaultCollapsed = false,
  children,
  className,
}: WoDetailSectionProps) {
  const [collapsed, setCollapsed] = useState(defaultCollapsed)
  const Chevron = collapsed ? ChevronRight : ChevronDown

  return (
    <section
      data-slot="wo-detail-section"
      className={cn('rounded-md border border-border bg-card', className)}
    >
      <div
        className={cn(
          'flex items-center justify-between gap-3 px-3 py-2.5',
          !collapsed && 'border-b border-border',
        )}
      >
        <button
          type="button"
          onClick={collapsible ? () => setCollapsed((c) => !c) : undefined}
          className={cn(
            'flex min-w-0 flex-1 items-center gap-2 text-left',
            collapsible ? 'cursor-pointer' : 'cursor-default',
          )}
          aria-expanded={collapsible ? !collapsed : undefined}
          tabIndex={collapsible ? 0 : -1}
        >
          {collapsible && (
            <Chevron className="size-3.5 shrink-0 text-muted-foreground" aria-hidden />
          )}
          {icon && (
            <span className="flex size-4 shrink-0 items-center justify-center text-muted-foreground">
              {icon}
            </span>
          )}
          <div className="min-w-0 flex-1">
            <div className="text-sm font-medium leading-tight">{title}</div>
            {hint && <div className="mt-0.5 text-xs text-muted-foreground">{hint}</div>}
          </div>
        </button>
        {right && <div className="flex shrink-0 items-center gap-1.5">{right}</div>}
      </div>
      {!collapsed && children}
    </section>
  )
}
