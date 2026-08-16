import { Badge } from '@/components/ui/badge'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'

interface WoStatusBadgeProps {
  status: string
}

/**
 * Badge for work-order status.
 *
 * ADR-0004: canonical WO statuses are `draft` / `posted`. Legacy `issued`
 * and `cancelled` гілки залишаємо defensively (стара БД-snapshot, можливі
 * прогалини у міграції тощо) — UI просто рендерить їх без падіння. Палітра
 * взята з `tokens.bundle.css` `--status-{x}-{fg,bg,glow}`.
 */
export function WoStatusBadge({ status }: WoStatusBadgeProps) {
  const dotStyle = statusDotStyle(status)
  return (
    <Badge
      className={cn(
        'inline-flex items-center gap-1.5 font-mono uppercase tracking-wide',
        statusClass(status),
      )}
    >
      {dotStyle && <span className="inline-block size-1.5 rounded-full" style={dotStyle} />}
      {statusLabel(status)}
    </Badge>
  )
}

function statusDotStyle(status: string): React.CSSProperties | null {
  switch (status) {
    case 'draft':
      return { background: 'var(--status-draft-fg)' }
    case 'issued':
      return { background: 'var(--status-issued-fg)', boxShadow: 'var(--status-issued-glow)' }
    case 'posted':
      return { background: 'var(--status-posted-fg)', boxShadow: 'var(--status-posted-glow)' }
    case 'cancelled':
      return {
        background: 'var(--status-cancelled-fg)',
        boxShadow: 'var(--status-cancelled-glow)',
      }
    default:
      return null
  }
}

function statusLabel(status: string): string {
  switch (status) {
    case 'draft':
      return messages.status.draft
    case 'issued':
      return messages.status.issued
    case 'posted':
      return messages.status.posted
    case 'cancelled':
      return messages.status.cancelled
    default:
      return status
  }
}

function statusClass(status: string): string {
  switch (status) {
    case 'draft':
      return 'bg-status-draft-bg text-status-draft border border-status-draft/30'
    case 'issued':
      return 'bg-status-issued-bg text-status-issued border border-status-issued/30'
    case 'posted':
      return 'bg-status-posted-bg text-status-posted border border-status-posted/30'
    case 'cancelled':
      return 'bg-status-cancelled-bg text-status-cancelled border border-status-cancelled/30'
    default:
      return 'bg-secondary text-secondary-foreground'
  }
}
