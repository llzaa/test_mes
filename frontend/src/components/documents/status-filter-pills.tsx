import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import type { DocStatus } from './doc-status-badge'

export type StatusFilterValue = DocStatus | 'all'

const LABELS: Record<StatusFilterValue, string> = {
  all: messages.documents.common.status.all,
  draft: messages.documents.common.status.draft,
  posted: messages.documents.common.status.posted,
}

const DEFAULT_KINDS: readonly StatusFilterValue[] = ['all', 'draft', 'posted']

interface StatusFilterPillsProps {
  value: StatusFilterValue
  onChange: (value: StatusFilterValue) => void
  /** Override which filter buttons are shown. Defaults to all/draft/posted (no cancelled per AGENTS.md rule 11). */
  kinds?: readonly StatusFilterValue[]
  className?: string
}

/**
 * Segmented status filter — mirrors mockup `StatusFilterPills`
 * (`MES Design System/ui_kits/mes-app/components/DocCommon.jsx:255`).
 *
 * Lime fill on the active button with the signature 8px lime glow.
 * NOTE: `cancelled` is intentionally absent — documents are reversed
 * via `unpost`, never terminally cancelled (AGENTS.md rule 11).
 */
export function StatusFilterPills({
  value,
  onChange,
  kinds = DEFAULT_KINDS,
  className,
}: StatusFilterPillsProps) {
  return (
    <div className={cn('inline-flex items-center gap-2', className)}>
      <span className="text-[10px] font-semibold uppercase tracking-[0.1em] text-text-secondary">
        {messages.documents.common.statusLabel}
      </span>
      <div className="inline-flex overflow-hidden rounded-md border border-border-light">
        {kinds.map((k, i) => {
          const active = value === k
          return (
            <button
              key={k}
              type="button"
              onClick={() => onChange(k)}
              data-active={active ? 'true' : 'false'}
              className={cn(
                'cursor-pointer border-0 px-3 py-[5px] font-sans text-[11.5px] transition-colors',
                i < kinds.length - 1 && 'border-r border-border-light',
                active
                  ? 'bg-accent font-semibold text-accent-fg [box-shadow:0_0_8px_rgba(174,234,0,0.4)]'
                  : 'bg-bg-card font-medium text-text-secondary hover:text-text-primary',
              )}
            >
              {LABELS[k]}
            </button>
          )
        })}
      </div>
    </div>
  )
}
