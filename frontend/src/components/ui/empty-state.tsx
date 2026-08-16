import { cn } from '@/lib/utils'
import { Inbox, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

/**
 * Empty-state card — circle icon + dashed border + title/body/CTA layout.
 *
 * Replaces the ad-hoc `<div className="rounded-md border border-border
 * bg-card p-8 text-center text-muted-foreground">…</div>` pattern that
 * appeared in 6+ list components. Keep `title` short and content-aligned
 * with the data type (e.g. "Нарядів ще немає"); use `body` for the
 * one-sentence guidance ("Створіть перший наряд через кнопку «Новий
 * наряд».") and pass an `action` slot for the primary CTA when relevant.
 */
interface EmptyStateProps {
  icon?: LucideIcon
  title?: string
  body?: string
  action?: ReactNode
  className?: string
}

export function EmptyState({
  icon: Icon = Inbox,
  title,
  body,
  action,
  className,
}: EmptyStateProps) {
  return (
    <div
      data-slot="empty-state"
      className={cn(
        'flex flex-col items-center rounded-lg border border-dashed border-border-light bg-card px-5 py-15 text-center',
        className,
      )}
    >
      <div className="mb-4 inline-flex size-14 items-center justify-center rounded-full border border-border bg-secondary">
        <Icon size={26} className="text-muted-foreground" strokeWidth={1.5} />
      </div>
      {title && <div className="mb-1.5 text-sm font-semibold tracking-tight">{title}</div>}
      {body && (
        <div className="mx-auto max-w-[360px] text-xs leading-relaxed text-muted-foreground">
          {body}
        </div>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}
